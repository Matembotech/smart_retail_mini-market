import 'dart:convert';

import 'package:flutter_test/flutter_test.dart';
import 'package:smart_retail_pos/features/auth/data/auth_session_store.dart';

import '../../support/auth_fixtures.dart';
import '../../support/fake_key_value_store.dart';

void main() {
  group('AuthSessionStore', () {
    late FakeKeyValueStore storage;
    late AuthSessionStore store;

    setUp(() {
      storage = FakeKeyValueStore();
      store = AuthSessionStore(storage);
    });

    test('returns null when no session is stored', () async {
      expect(await store.load(), isNull);
      expect(store.session, isNull);
    });

    test('saves, exposes and reloads the session', () async {
      final session = sampleSession();
      await store.save(session);

      expect(store.session, same(session));
      expect(storage.values[AuthSessionStore.storageKey], isNotNull);

      final reloaded = await AuthSessionStore(storage).load();
      expect(reloaded?.accessToken, session.accessToken);
      expect(reloaded?.refreshToken, session.refreshToken);
      expect(reloaded?.user.fullName, session.user.fullName);
      expect(reloaded?.user.permissions, session.user.permissions);
    });

    test('clears the in-memory and persisted session', () async {
      await store.save(sampleSession());
      await store.clear();

      expect(store.session, isNull);
      expect(storage.values, isEmpty);
      expect(await store.load(), isNull);
    });

    test('drops corrupted or malformed stored sessions', () async {
      storage.values[AuthSessionStore.storageKey] = '{not-json';
      expect(await store.load(), isNull);
      expect(storage.values, isEmpty);

      storage.values[AuthSessionStore.storageKey] = jsonEncode(
        <String, dynamic>{'access_token': 'only-token'},
      );
      expect(await store.load(), isNull);
      expect(storage.values, isEmpty);
    });
  });
}
