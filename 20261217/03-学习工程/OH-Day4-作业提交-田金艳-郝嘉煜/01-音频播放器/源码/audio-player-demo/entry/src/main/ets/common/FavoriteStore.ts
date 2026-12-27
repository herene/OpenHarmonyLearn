import { preferences } from '@kit.ArkData';
import { common } from '@kit.AbilityKit';

const PREFERENCES_NAME: string = 'audio_player_preferences';
const FAVORITE_KEY: string = 'favorite_song_keys';

export default class FavoriteStore {
  async load(context: common.Context): Promise<Array<string>> {
    try {
      const store = await preferences.getPreferences(context, { name: PREFERENCES_NAME });
      const value = await store.get(FAVORITE_KEY, '[]');
      if (typeof value !== 'string') {
        return [];
      }
      const parsed = JSON.parse(value) as Array<string>;
      if (!Array.isArray(parsed)) {
        return [];
      }
      return parsed.filter((key: string) => typeof key === 'string');
    } catch (err) {
      return [];
    }
  }

  async save(context: common.Context, favoriteKeys: Array<string>): Promise<void> {
    try {
      const store = await preferences.getPreferences(context, { name: PREFERENCES_NAME });
      await store.put(FAVORITE_KEY, JSON.stringify(favoriteKeys));
      await store.flush();
    } catch (err) {
      // Favorites are a convenience feature; a storage failure must not break playback.
    }
  }
}
