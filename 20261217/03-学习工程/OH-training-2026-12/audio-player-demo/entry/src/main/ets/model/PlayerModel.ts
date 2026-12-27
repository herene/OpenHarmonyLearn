import { media } from '@kit.MediaKit';
import { BusinessError } from '@kit.BasicServicesKit'

import Logger from '../common/Logger';
import { Song, PlayerState, PlayMode, IPlayer, RemoteRestoreInfo } from '../common/Types';
import Constants from '../common/Constants';
import Background from '../common/Background';
import { common } from '@kit.AbilityKit';
import Global from '../common/Global';
import { avSession } from '@kit.AVSessionKit';
import { Content } from '@kit.ArkUI';
import Network, { NetworkResponse } from '@system.network';

const TAG: string = '[PlayerModel]'

enum AVPlayerState {
  IDLE = 'idle',
  INITIALIZED = 'initialized',
  PREPARED = 'prepared',
  PLAYING = 'playing',
  PAUSED = 'paused',
  COMPLETED = 'completed'
}

export class PlayerManager {
  state: PlayerState = PlayerState.NOT_INITIALIZED;
  player: media.AVPlayer;
  playList: Array<Song> = [];

  parent: IPlayer;
  context: common.Context;

  currentTime: number = 0; // current playback time
  timerId: number = Constants.DEFAULT_TIMER_ID; // current timer to update progress bar
  private pendingPlayIndex: number = -1;
  private pendingSeekTo: number = 0;

  constructor(context: common.Context) {
    this.context = context;
    Logger.info(TAG, 'create AVPlayer');
    media.createAVPlayer((error: BusinessError, player: media.AVPlayer) => {
      if (player != null) {
        this.player = player;
        this.setPlayerCallback();
        this.setState(PlayerState.IDLE);
        this.playPendingIfReady();
      } else {
        Logger.error(TAG, 'create AVPlayer error, message = ' + error.message);
      }
    });
  }

  setPlayList(playList: Array<Song>) {
    this.playList = playList;
  }

  setParent(parent: IPlayer) {
    this.parent = parent;
  }

  setPlayerCallback() {
    this.player.on('stateChange', async (state) => {
      switch (state) {
        case AVPlayerState.IDLE:
          Logger.info(TAG, 'Player goes to IDLE');
          this.setState(PlayerState.IDLE)
          Global.SessionManager.setState(avSession.PlaybackState.PLAYBACK_STATE_IDLE);
          break;
        case AVPlayerState.INITIALIZED: // after the playback source is set
          this.setState(PlayerState.INITIALIZED);
          this.player.prepare();
          break;
        case AVPlayerState.PREPARED:
          Logger.info(TAG, 'Music is prepared, duration = ' + this.player.duration);
          this.setState(PlayerState.PREPARED);
          Global.SessionManager.setState(avSession.PlaybackState.PLAYBACK_STATE_PREPARE);
          if (this.currentTime > 0) {
            this.player.seek(this.currentTime);
          }
          this.player.play();
          break;
        case AVPlayerState.PLAYING:
          Logger.info(TAG, 'Music is playing now, current = ' + this.currentTime);
          this.setState(PlayerState.PLAYING);
          Global.SessionManager.setState(avSession.PlaybackState.PLAYBACK_STATE_PLAY);
          Background.startBackgroundRunning(this.context);
          this.startProgressChange();
          break;
        case AVPlayerState.PAUSED:
          Logger.info(TAG, 'Player is paused at ' + this.player.currentTime);
          this.setState(PlayerState.PAUSED);
          Global.SessionManager.setState(avSession.PlaybackState.PLAYBACK_STATE_PAUSE);
          this.currentTime = this.player.currentTime;
          Background.stopBackgroundRunning(this.context);
          break;
        case AVPlayerState.COMPLETED:
          Logger.info(TAG, 'Music is completed');
          this.setState(PlayerState.COMPLETED)
          Global.SessionManager.setState(avSession.PlaybackState.PLAYBACK_STATE_COMPLETED);
          this.playNext();
          break;
        default:
          Logger.error(TAG, 'Unhandled state: ' + state);
          break;
      }
    });
    this.player.on('error', (error: BusinessError) => {
      Logger.error(TAG, 'Error occurred: ' + error.message);
    });
  }

  async playIndex(index: number, seekTo: number = 0) {
    if (index < 0 || index >= this.playList.length) {
      Logger.error(TAG, `play index ${index} out of range`);
      return;
    }
    this.parent.songIndex = index;
    if (this.player === undefined) {
      // A remote continuation can arrive while the native AVPlayer is still being created.
      this.pendingPlayIndex = index;
      this.pendingSeekTo = Math.max(0, seekTo);
      return;
    }
    this.play(this.playList[index].avFd, seekTo);
  }

  private playPendingIfReady(): void {
    if (this.pendingPlayIndex < 0 || this.player === undefined) {
      return;
    }
    const index = this.pendingPlayIndex;
    const seekTo = this.pendingSeekTo;
    this.pendingPlayIndex = -1;
    this.pendingSeekTo = 0;
    this.playIndex(index, seekTo);
  }

  async play(avFd: media.AVFileDescriptor, seekTo: number = 0) {
    Logger.info(TAG, 'Start to play ');
    this.clearTimer();
    if (this.state !== PlayerState.IDLE) {
      Logger.info(TAG, `Current state: ${this.state}, reset to IDLE`);
      await this.player.reset();
    }
    this.currentTime = Math.max(0, seekTo);
    this.player.fdSrc = avFd;
  }

  async seek(seekTo: number) {
    const target = Math.max(0, seekTo);
    Logger.info(TAG, 'Seek to ' + target);
    await this.player.seek(target);
    this.currentTime = target;
    this.parent.current = target;
  }

  async pause() {
    Logger.info(TAG, 'Pause');
    this.clearTimer();
    await this.player.pause();
  }

  async resume() {
    Logger.info(TAG, 'Try to resume');
    if (this.state !== PlayerState.PAUSED)
      return
    await this.player.play();
  }

  async release() {
    Logger.info(TAG, 'Release the player');
    if (this.state !== PlayerState.NOT_INITIALIZED) {
      this.clearTimer();
      await this.player.release();
      this.player = undefined;
      Global.SessionManager.setState(avSession.PlaybackState.PLAYBACK_STATE_RELEASED);
      this.setState(PlayerState.NOT_INITIALIZED);
    }
  }

  startProgressChange() {
    this.parent.current = this.currentTime;
    this.parent.total = this.player.duration;
    /* update progress bar every second */
    this.timerId = setInterval(() => {
      this.currentTime = this.player.currentTime;
      this.parent.current = this.player.currentTime;
    }, 1000);
  }

  clearTimer() {
    if (this.timerId !== Constants.DEFAULT_TIMER_ID) {
      clearInterval(this.timerId);
      this.timerId = Constants.DEFAULT_TIMER_ID;
    }
  }

  setState(newState: PlayerState) {
    if (this.state !== newState) {
      this.state = newState;
      this.parent.playerState = newState;
    }
  }

  exportRestoreInfo(): RemoteRestoreInfo {
    return {
      shouldContinue: true,
      playIndex: this.parent.songIndex,
      currentTime: this.currentTime
    };
  }

  playNext(manual: boolean = false) {
    const total = this.playList.length;
    if (total === 0) {
      return;
    }

    const currentIndex = this.parent.songIndex;
    let mode = this.parent.playMode;
    if (manual && mode === PlayMode.SINGLE_LOOP) {
      // Pressing Next should move on; single-loop only controls automatic end-of-track behavior.
      mode = PlayMode.SEQUENTIAL;
    }

    if (mode === PlayMode.SINGLE_LOOP) {
      this.playIndex(currentIndex, 0);
      return;
    }

    if (mode === PlayMode.RANDOM) {
      let nextIndex = currentIndex;
      if (total > 1) {
        let candidate = Math.floor(Math.random() * total);
        if (candidate === currentIndex) {
          candidate = (candidate + 1) % total;
        }
        nextIndex = candidate;
      }
      this.playIndex(nextIndex, 0);
      return;
    }

    this.playIndex((currentIndex + 1) % total, 0);
  }
}




