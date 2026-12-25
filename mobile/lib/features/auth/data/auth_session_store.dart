import 'dart:convert';

import '../../../core/storage/key_value_store.dart';
import '../domain/auth_models.dart';

/// Persists the current session in secure storage and keeps an in-memory copy
/// for synchronous token access by the HTTP layer.
class AuthSessionStore {
  AuthSessionStore(this._storage);

  static const String storageKey = 'auth_session';

  final KeyValueStore _storage;
  AuthSession? _session;

  AuthSession? get session => _session;

  Future<AuthSession?> load() async {
    try {
      final raw = await _storage.read(storageKey);
      if (raw == null || raw.isEmpty) {
        _session = null;
        return null;
      }
      final decoded = jsonDecode(raw);
      if (decoded is! Map) {
        await clear();
        return null;
      }
      final restored = AuthSession.fromJson(Map<String, dynamic>.from(decoded));
      _session = restored;
      return restored;
    } catch (_) {
      await clear();
      return null;
    }
  }

  Future<void> save(AuthSession session) async {
    _session = session;
    await _storage.write(storageKey, jsonEncode(session.toJson()));
  }

  Future<void> clear() async {
    _session = null;
    await _storage.delete(storageKey);
  }
}
