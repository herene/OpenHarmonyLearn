// Node.js 18+; AUDIO_PLAYER_TYPESCRIPT_PATH points to the SDK's typescript.js.
// Exercise the real model with native subscriptions that can expire silently,
// independent manager instances, retained old callbacks, and controllable timers.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const test = require('node:test');
const vm = require('node:vm');
const ts = require(process.env.AUDIO_PLAYER_TYPESCRIPT_PATH || 'typescript');
const source = fs.readFileSync(path.join(__dirname, '../entry/src/main/ets/model/RemoteDeviceModel.ts'), 'utf8');
const compiled = ts.transpileModule(source, {
  compilerOptions: { module: ts.ModuleKind.CommonJS, target: ts.ScriptTarget.ES2020 }
}).outputText;
const boardA = { deviceId: 'device-a', networkId: 'network-a', deviceName: 'lyh-oh-1', deviceType: 0 };
const boardB = { deviceId: 'device-b', networkId: 'network-b', deviceName: 'lyh-oh-2', deviceType: 0 };

function fixture({ manualTimers = false, duration = 60000, expiryCode = 401 } = {}) {
  const timers = new Map();
  let nextTimer = 0;
  const platform = {
    available: [boardA, boardB], instances: [], releases: [], releaseError: undefined,
    createDeviceManager() {
      const callbacks = new Map();
      const native = {
        callbacks, active: false, unbindCalls: [], startCalls: 0, stopCalls: 0,
        startError: undefined, stopError: undefined, onUnbind: () => {}, bindCallback: undefined,
        get available() { return platform.available; },
        set available(value) { platform.available = value; },
        on: (event, callback) => callbacks.set(event, callback),
        off: event => callbacks.delete(event),
        getAvailableDeviceListSync() { return platform.available; },
        unbindTarget(id) { this.unbindCalls.push(id); this.onUnbind(id); },
        bindTarget(id, params, callback) { this.bindCallback = callback; },
        startDiscovering() {
          this.startCalls++;
          if (this.startError) throw this.startError;
          if (this.active) throw { code: 11600104, message: 'Discovery already active' };
          this.active = true;
        },
        stopDiscovering() {
          this.stopCalls++;
          if (this.stopError) throw this.stopError;
          if (!this.active) throw { code: expiryCode, message: 'Parameter error.' };
          this.active = false;
        }
      };
      platform.instances.push(native);
      return native;
    },
    releaseDeviceManager(native) {
      platform.releases.push(native);
      if (platform.releaseError) throw platform.releaseError;
      native.active = false;
    },
    DeviceStateChange: { AVAILABLE: 1, UNAVAILABLE: 2 }
  };
  const exports = {};
  const logger = { info() {}, warn() {}, error() {} };
  vm.runInNewContext(compiled, {
    exports,
    require(name) {
      if (name === '@kit.DistributedServiceKit') return { distributedDeviceManager: platform };
      if (name === '../common/Logger') return { default: logger };
      throw new Error(`Unexpected runtime dependency: ${name}`);
    },
    setTimeout(callback, delay) {
      const id = ++nextTimer;
      timers.set(id, { callback, delay });
      if (delay === 500 && !manualTimers) queueMicrotask(() => {
        if (timers.delete(id)) callback();
      });
      return id;
    },
    clearTimeout(id) { timers.delete(id); }
  });
  const manager = new exports.RemoteDeviceManager(duration);
  const notices = [];
  manager.addDiscoveryNoticeListener(message => notices.push(message));
  manager.initialize();
  manager.restartDiscover();
  const native = platform.instances[0];
  const callbacks = native.callbacks;
  callbacks.get('discoverSuccess')({ device: boardA });
  callbacks.get('discoverSuccess')({ device: boardB });
  function fireTimer(delay) {
    const match = [...timers].find(([, timer]) => timer.delay === delay);
    assert.ok(match, `No timer with delay ${delay}`);
    timers.delete(match[0]);
    return match[1].callback();
  }
  return { manager, native, callbacks, timers, platform, notices, fireTimer };
}
const ids = devices => Array.from(devices, device => device.deviceId);

function unbindImmediately(native) {
  native.onUnbind = id => { native.available = native.available.filter(device => device.deviceId !== id); };
}

test('confirmed unbind restarts discovery and waits for a fresh peer result', async () => {
  const { manager, native, callbacks } = fixture();
  unbindImmediately(native);
  const result = await manager.unbindDevice(boardA.deviceId);
  assert.equal(result.discoveryStarted, true);
  assert.deepEqual(native.unbindCalls, ['device-a']);
  assert.deepEqual(ids(manager.exportBoundList()), ['device-b']);
  assert.deepEqual(ids(manager.exportDeviceList()), []);
  assert.equal(native.startCalls, 2);
  assert.equal(native.stopCalls, 1);
  callbacks.get('discoverSuccess')({ device: { ...boardA, networkId: '' } });
  assert.deepEqual(ids(manager.exportDeviceList()), ['device-a']);
});

test('explicit Discover recovers a subscription silently expired by the system', async () => {
  const { manager, native, platform } = fixture();
  native.active = false; // System timeout without discoverFailure.
  manager.restartDiscover();
  assert.equal(native.stopCalls, 1);
  assert.equal(platform.releases.length, 1);
  assert.equal(platform.instances.length, 2);
  assert.equal(platform.instances[1].startCalls, 1);
  assert.equal(platform.instances[1].active, true);
  assert.deepEqual(ids(manager.exportBoundList()), ['device-a', 'device-b']);
});

test('Stop after native expiry cleans up without starting, then Discover works', async () => {
  const { manager, native, platform } = fixture();
  native.active = false;
  manager.stopDiscover();
  const replacement = platform.instances[1];
  assert.equal(replacement.startCalls, 0);
  manager.restartDiscover();
  assert.equal(replacement.startCalls, 1);
});

test('string error code 401 from native synchronous exceptions also recovers on Discover', () => {
  const { manager, native, platform } = fixture({ expiryCode: '401' });
  native.active = false;
  manager.restartDiscover();
  assert.equal(platform.releases.length, 1);
  assert.equal(platform.instances[1].active, true);
});

test('a delayed timer also recovers the firmware string error code', () => {
  const { manager, native, platform, fireTimer, notices } = fixture({ expiryCode: '401' });
  native.active = false;
  fireTimer(60000);
  assert.equal(platform.instances.length, 2);
  assert.match(notices[0], /round finished/);
  manager.restartDiscover();
  assert.equal(platform.instances[1].active, true);
});

test('Unbind after silent expiry recovers string 401 and receives a new unbound peer', async () => {
  const { manager, native, platform } = fixture({ expiryCode: '401' });
  unbindImmediately(native);
  native.active = false;
  const result = await manager.unbindDevice(boardA.deviceId);
  assert.equal(result.discoveryStarted, true);
  assert.deepEqual(ids(manager.exportBoundList()), ['device-b']);
  assert.deepEqual(ids(manager.exportDeviceList()), []);
  const replacement = platform.instances[1];
  assert.equal(replacement.active, true);
  replacement.callbacks.get('discoverSuccess')({ device: { ...boardA, networkId: '' } });
  assert.deepEqual(ids(manager.exportDeviceList()), ['device-a']);
});

test('release failure is surfaced, and a later retry can clean up the retained handle', async () => {
  const { manager, native, platform } = fixture();
  native.active = false;
  platform.releaseError = new Error('Release failed');
  assert.throws(() => manager.restartDiscover(), /Release failed/);
  assert.equal(platform.instances.length, 1);
  platform.releaseError = undefined;
  manager.restartDiscover();
  assert.equal(platform.instances.length, 2);
  assert.equal(platform.instances[1].active, true);
});

test('a permission failure from Stop is reported rather than treated as expired', async () => {
  const { manager, native, platform } = fixture();
  native.stopError = { code: 201, message: 'Permission denied' };
  assert.throws(() => manager.stopDiscover(), error => error.code === 201);
  assert.equal(platform.releases.length, 0);
  assert.equal(native.startCalls, 1);
});

test('start failure does not retry indefinitely and can recover on the next explicit request', async () => {
  const { manager, native, platform } = fixture();
  native.startError = new Error('Discovery unavailable');
  assert.throws(() => manager.restartDiscover(), /Discovery unavailable/);
  assert.equal(native.startCalls, 2);
  assert.equal(platform.releases.length, 0);
  manager.restartDiscover();
  assert.equal(platform.releases.length, 1);
  assert.equal(platform.instances[1].active, true);
});

test('asynchronous discovery failure notifies the UI and supports a new session', async () => {
  const { manager, callbacks, platform, notices, timers } = fixture();
  callbacks.get('discoverFailure')({ reason: 42 });
  assert.match(notices[0], /42/);
  assert.equal(timers.size, 0);
  manager.restartDiscover();
  assert.equal(platform.instances[1].active, true);
});

test('a new round ignores callbacks and deadline from the previous round', async () => {
  const { manager, native, callbacks, timers } = fixture();
  native.available = [];
  manager.refreshBoundList();
  const oldSuccess = callbacks.get('discoverSuccess');
  const oldFailure = callbacks.get('discoverFailure');
  const oldTimer = [...timers.values()][0].callback;
  manager.restartDiscover();
  oldSuccess({ device: boardA });
  oldFailure({ reason: 1 });
  oldTimer();
  assert.deepEqual(ids(manager.exportDeviceList()), []);
  assert.equal(native.active, true);
  callbacks.get('discoverSuccess')({ device: boardB });
  assert.deepEqual(ids(manager.exportDeviceList()), ['device-b']);
});

test('old manager callbacks cannot clear or contaminate the replacement', async () => {
  const { manager, native, callbacks, platform } = fixture();
  const old = new Map(callbacks);
  native.active = false;
  manager.restartDiscover();
  old.get('serviceDie')({});
  old.get('deviceStateChange')({ action: 2, device: boardA });
  old.get('discoverSuccess')({ device: boardA });
  old.get('discoverFailure')({ reason: 1 });
  assert.equal(manager.isReady(), true);
  assert.equal(platform.instances[1].active, true);
  assert.deepEqual(ids(manager.exportBoundList()), ['device-a', 'device-b']);
});

test('the application deadline stops the native scan and allows another round', async () => {
  const { manager, native, fireTimer, notices, timers } = fixture({ duration: 1000 });
  fireTimer(1000);
  assert.equal(native.active, false);
  assert.match(notices[0], /round finished/);
  assert.equal(timers.size, 0);
  manager.restartDiscover();
  assert.equal(native.active, true);
  assert.equal(native.startCalls, 2);
});

test('a delayed deadline recovers a native subscription that already expired', async () => {
  const { native, platform, fireTimer, notices } = fixture();
  native.active = false;
  fireTimer(60000);
  assert.equal(platform.instances.length, 2);
  assert.equal(platform.instances[1].startCalls, 0);
  assert.match(notices[0], /round finished/);
});

test('failed deadline cleanup is visible and does not create a retry loop', async () => {
  const { native, fireTimer, notices, timers } = fixture();
  native.stopError = new Error('Service unavailable');
  fireTimer(60000);
  assert.match(notices[0], /Could not finish discovery.*Service unavailable/);
  assert.equal(timers.size, 0);
});

test('unbind starts a new round after the preceding round finished', async () => {
  const { manager, native, fireTimer } = fixture();
  fireTimer(60000);
  unbindImmediately(native);
  const result = await manager.unbindDevice(boardA.deviceId);
  assert.equal(result.discoveryStarted, true);
  assert.equal(native.startCalls, 2);
});

test('API failure preserves the bound row and exposes the system error', async () => {
  const { manager, native } = fixture();
  native.onUnbind = () => { throw { code: 201, message: 'Permission denied' }; };
  await assert.rejects(manager.unbindDevice(boardA.deviceId), error => {
    assert.match(error.message, /Permission denied/);
    assert.match(error.message, /code=201/);
    return true;
  });
  assert.deepEqual(ids(manager.exportBoundList()), ['device-a', 'device-b']);
});

test('a late UNKNOWN state after successful binding cannot erase a currently available peer', async () => {
  const { manager, native, callbacks } = fixture();
  const pending = manager.bindDevice(boardA.deviceId);
  native.bindCallback(null, { deviceId: boardA.deviceId });
  await pending;
  callbacks.get('deviceStateChange')({ action: 0, device: boardA });
  assert.deepEqual(ids(manager.exportBoundList()), ['device-a', 'device-b']);
});

test('UNKNOWN does not present a peer as bound when the current available list excludes it', () => {
  const { manager, native, callbacks } = fixture();
  native.available = [boardB];
  callbacks.get('deviceStateChange')({ action: 0, device: boardA });
  assert.deepEqual(ids(manager.exportBoundList()), ['device-b']);
});

test('pending unbind blocks competing operations and defers expiry until a fresh round starts', async () => {
  const { manager, native, fireTimer, timers } = fixture({ manualTimers: true });
  const pending = manager.unbindDevice(boardA.deviceId);
  await assert.rejects(manager.unbindDevice(boardB.deviceId), /being unbound/);
  await assert.rejects(manager.bindDevice(boardB.deviceId), /being unbound/);
  await assert.rejects(manager.startRemoteAbility({ startAbility() { assert.fail('Unexpected remote start'); } }, {}),
    /being unbound/);
  assert.throws(() => manager.restartDiscover(), /being unbound/);
  assert.throws(() => manager.stopDiscover(), /being unbound/);
  fireTimer(60000);
  assert.equal(native.stopCalls, 0);
  native.available = [boardB];
  fireTimer(500);
  assert.equal((await pending).discoveryStarted, true);
  assert.equal(native.active, true);
  assert.equal([...timers.values()].filter(timer => timer.delay === 60000).length, 1);
});

test('pending PIN binding prevents rebuild and handles deferred expiry after completion', async () => {
  const { manager, native, platform, fireTimer } = fixture();
  const pending = manager.bindDevice(boardA.deviceId);
  assert.throws(() => manager.restartDiscover(), /being bound/);
  assert.throws(() => manager.stopDiscover(), /being bound/);
  await assert.rejects(manager.unbindDevice(boardA.deviceId), /being bound/);
  await assert.rejects(manager.bindDevice(boardB.deviceId), /being bound/);
  fireTimer(60000);
  assert.equal(native.stopCalls, 0);
  assert.equal(platform.releases.length, 0);
  native.active = false; // PIN dialog outlived the system discovery subscription.
  native.bindCallback(null, { deviceId: boardA.deviceId });
  await pending;
  assert.equal(platform.releases.length, 1);
  assert.deepEqual(ids(manager.exportBoundList()), ['device-a', 'device-b']);
});

test('service death rejects an outstanding bind without waiting indefinitely for its callback', async () => {
  const { manager, callbacks } = fixture();
  const pending = manager.bindDevice(boardA.deviceId);
  callbacks.get('serviceDie')({});
  await assert.rejects(pending, /disconnected during binding/);
  manager.restartDiscover();
  assert.equal(manager.isReady(), true);
});

test('unbind timeout preserves the row and releases the operation lock', async () => {
  const { manager, native } = fixture();
  await assert.rejects(manager.unbindDevice(boardA.deviceId), /still available/);
  assert.deepEqual(ids(manager.exportBoundList()), ['device-a', 'device-b']);
  unbindImmediately(native);
  await manager.unbindDevice(boardA.deviceId);
  assert.deepEqual(native.unbindCalls, ['device-a', 'device-a']);
});

test('service death during unbinding rejects instead of treating the cleared map as confirmation', async () => {
  const { manager, callbacks, fireTimer } = fixture({ manualTimers: true });
  const pending = manager.unbindDevice(boardA.deviceId);
  callbacks.get('serviceDie')({});
  fireTimer(500);
  await assert.rejects(pending, /service restarted/);
});

test('stale selection never calls the native unbind API', async () => {
  const { manager, native } = fixture();
  native.available = [boardB];
  await assert.rejects(manager.unbindDevice(boardA.deviceId), /no longer available/);
  assert.deepEqual(native.unbindCalls, []);
});

test('successful unbind with failed rediscovery returns a distinct partial-success result', async () => {
  const { manager, native } = fixture();
  unbindImmediately(native);
  native.startError = new Error('Discovery temporarily unavailable');
  const result = await manager.unbindDevice(boardA.deviceId);
  assert.equal(result.discoveryStarted, false);
  assert.match(result.discoveryError, /Discovery temporarily unavailable/);
  assert.deepEqual(ids(manager.exportBoundList()), ['device-b']);
});
