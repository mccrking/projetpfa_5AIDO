import 'package:flutter_test/flutter_test.dart';
import 'package:ressenti/api.dart';
import 'package:ressenti/controller.dart';

import 'store_test.dart' show testStore, data;

void main() {
  test(
    'Live Docker API: offline queue, conflict preservation and explicit resolution',
    () async {
      final store = await testStore();
      addTearDown(store.db.close);
      final c = JournalController(store, JournalApi(), store.vault);
      const password = 'IntegrationOnlyPassword42';
      await c.authenticate(
        'flutter-${DateTime.now().microsecondsSinceEpoch}@example.org',
        password,
        'Integration',
        true,
      );
      addTearDown(() async {
        if (c.user != null) await c.erase(password);
      });
      await c.consent(analysis: false, sync: true);
      await store.save(c.owner, data('first'));
      await c.reload();
      await store.save(
        c.owner,
        data('offline second'),
        existing: c.entries.single,
      );
      await c.synchronize();
      expect(c.entries.single['version'], 2);
      expect(c.entries.single['pending'], 0);
      final id = c.entries.single['id'];
      final remote = await c.api.request('GET', '/entries/$id');
      expect(remote['data']['text'], 'offline second');
      await c.api.request('PUT', '/entries/$id', {
        'expected_version': 2,
        'data': data('other device'),
      });
      await store.save(
        c.owner,
        data('offline third'),
        existing: c.entries.single,
      );
      await c.reload();
      await store.save(
        c.owner,
        data('offline fourth'),
        existing: c.entries.single,
      );
      await c.reload();
      await expectLater(c.synchronize(), throwsA(isA<ApiFailure>()));
      expect(c.entries.single['data']['text'], 'offline fourth');
      expect(c.entries.single['conflict'], 1);
      expect(
        (await c.api.request('GET', '/entries/$id'))['data']['text'],
        'other device',
      );
      await c.resolve(c.entries.single, true);
      await c.synchronize();
      expect(c.entries.length, 2);
      expect(
        c.entries.map((e) => e['data']['text']),
        containsAll(['other device', 'offline fourth']),
      );
      final local = c.entries.firstWhere(
        (e) => e['data']['text'] == 'offline fourth',
      );
      await expectLater(c.analyzeEntry(local), throwsA(isA<ApiFailure>()));
      await store.remove(c.owner, local);
      await c.synchronize();
      expect(c.entries.length, 1);
    },
    skip: !const bool.fromEnvironment('RUN_LIVE_API'),
    timeout: const Timeout(Duration(minutes: 2)),
  );
}
