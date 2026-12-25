import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:uuid/uuid.dart';

import 'key_value_store.dart';

/// Stable per-install identifier used for sessions, sync and audit trails.
class DeviceIdService {
  DeviceIdService(this._store, {Uuid? uuid}) : _uuid = uuid ?? const Uuid();

  static const String storageKey = 'device_id';

  final KeyValueStore _store;
  final Uuid _uuid;

  Future<String> getOrCreate() async {
    final existing = await _store.read(storageKey);
    if (existing != null && existing.isNotEmpty) return existing;
    final generated = _uuid.v4();
    await _store.write(storageKey, generated);
    return generated;
  }

  Future<String> deviceInfoLabel() async =>
      'smart-retail-pos:${await getOrCreate()}';
}

final deviceIdServiceProvider = Provider<DeviceIdService>(
  (ref) => DeviceIdService(ref.watch(keyValueStoreProvider)),
);
