import 'dart:convert';
import 'dart:io';

import 'package:flutter_test/flutter_test.dart';
import 'package:sqflite_common_ffi/sqflite_ffi.dart';
import 'package:ressenti/store.dart';

class MemoryVault implements KeyVault {
  final values = <String, String>{};
  @override
  Future<String?> read(String key) async => values[key];
  @override
  Future<void> write(String key, String value) async {
    values[key] = value;
  }

  @override
  Future<void> remove(String key) async {
    values.remove(key);
  }
}

Future<JournalStore> testStore() async {
  sqfliteFfiInit();
  final db = await databaseFactoryFfi.openDatabase(inMemoryDatabasePath);
  await JournalStore.createSchema(db);
  return JournalStore(db, MemoryVault());
}

Map<String, dynamic> data(String text) => {
  'text': text,
  'title': 'Private title',
  'journal_date': '2026-11-19',
  'language': 'fr',
  'self_rating': 4,
  'tags': [],
};

void main() {
  test('Offline note and pending sync survive reopening SQLite', () async {
    sqfliteFfiInit();
    final directory = await Directory.systemTemp.createTemp(
      'ressenti-offline-',
    );
    addTearDown(() => directory.delete(recursive: true));
    final path = '${directory.path}${Platform.pathSeparator}journal.db';
    final vault = MemoryVault();
    const owner = 'alice';
    const text = 'A private note written while offline';

    final originalDb = await databaseFactoryFfi.openDatabase(path);
    late final List<Map<String, dynamic>> pending;
    try {
      await JournalStore.createSchema(originalDb);
      final store = JournalStore(originalDb, vault);
      await store.key(owner);
      await store.save(owner, data(text));
      pending = await store.changes(owner);
      expect(pending.single['operation'], 'create');
    } finally {
      await originalDb.close();
    }

    final reopenedDb = await databaseFactoryFfi.openDatabase(path);
    addTearDown(reopenedDb.close);
    final reopenedStore = JournalStore(reopenedDb, vault);
    final entry = (await reopenedStore.entries(owner)).single;
    expect(entry['data']['text'], text);
    expect(entry['id'], pending.single['entry_id']);
    expect(await reopenedStore.changes(owner), pending);
    for (final table in ['entries', 'outbox']) {
      final row = (await reopenedDb.query(table)).single;
      expect(row['payload'], isNot(contains(text)));
    }
  });

  test(
    'Photos stay encrypted locally and are removed with the entry',
    () async {
      final store = await testStore();
      addTearDown(store.db.close);
      await store.key('alice');
      await store.save('alice', data('Journal with a photo'));
      final entry = (await store.entries('alice')).single;
      final identifier = entry['id'] as String;
      final pending = await store.changes('alice');
      final photo = [1, 5, 6, 12, 24, 48];
      final photoKey = JournalStore.photoKey(identifier);
      await store.savePhoto('alice', identifier, photo);
      expect(await store.readDraft('alice', photoKey), {
        'image': base64Encode(photo),
      });
      expect(await store.readDraft('bob', photoKey), isNull);
      final row = (await store.db.query('drafts')).single;
      expect(row['payload'], isNot(contains(base64Encode(photo))));
      expect(await store.changes('alice'), pending);
      await store.remove('alice', entry);
      expect(await store.readDraft('alice', photoKey), isNull);
      await expectLater(
        store.savePhoto('alice', identifier, photo),
        throwsStateError,
      );
    },
  );

  test(
    'Analysis feedback stays local through sync and belongs to its result',
    () async {
      final store = await testStore();
      addTearDown(store.db.close);
      await store.key('alice');
      final journal = data('Entry with an analysis');
      await store.save('alice', journal);
      final entry = (await store.entries('alice')).single;
      final id = entry['id'] as String;
      final originalQueue = await store.changes('alice');
      final analysis = {
        'status': 'estimated',
        'emotions': ['joy'],
      };
      final feedback = {
        'kind': 'correction',
        'emotions': ['fear'],
        'note': 'Mon propre ressenti',
      };
      await store.setAnalysis('alice', id, analysis);
      await store.setAnalysisFeedback('alice', id, feedback);
      expect(
        (await store.entries('alice')).single['analysis_feedback'],
        feedback,
      );
      expect((await store.entries('alice')).single['analysis'], analysis);
      expect(await store.changes('alice'), originalQueue);
      expect(
        (await store.db.query('entries')).single['payload'],
        isNot(contains(feedback['note'])),
      );

      await store.acceptSync('alice', {
        'results': [
          {
            'entry_id': id,
            'mutation_id': entry['mutation'],
            'status': 'applied',
            'version': 1,
          },
        ],
        'changes': [
          {
            'id': id,
            'data': journal,
            'analysis': null,
            'version': 1,
            'deleted': false,
          },
        ],
        'cursor': 1,
      });
      expect(
        (await store.entries('alice')).single['analysis_feedback'],
        feedback,
      );
      expect((await store.entries('alice')).single['analysis'], analysis);
      expect(await store.changes('alice'), isEmpty);
      await store.setAnalysis('alice', id, {
        ...analysis,
        'entry_id': 'new-request-id',
      });
      expect(
        (await store.entries('alice')).single['analysis_feedback'],
        feedback,
      );
      await store.setAnalysis('alice', id, {
        'status': 'estimated',
        'emotions': ['fear'],
      });
      expect(
        (await store.entries('alice')).single['analysis_feedback'],
        isNull,
      );
    },
  );

  test(
    'SQLite encrypts journal and outbox; accounts remain isolated',
    () async {
      final store = await testStore();
      addTearDown(store.db.close);
      await store.key('alice');
      await store.save('alice', data('Secret diary sentence'));
      final raw = await store.db.query('entries');
      final queue = await store.db.query('outbox');
      expect(
        jsonEncode([raw, queue]),
        isNot(contains('Secret diary sentence')),
      );
      expect(jsonEncode([raw, queue]), isNot(contains('Private title')));
      expect(
        (await store.entries('alice')).single['data']['text'],
        'Secret diary sentence',
      );
      expect(await store.entries('bob'), isEmpty);
      await expectLater(
        store.unseal('bob', raw.single['payload'] as String),
        throwsA(anything),
      );
    },
  );
  test(
    'Offline updates have immutable operations and stable retry IDs',
    () async {
      final store = await testStore();
      addTearDown(store.db.close);
      await store.key('alice');
      await store.save('alice', data('first'));
      var local = (await store.entries('alice')).single;
      final original = (await store.changes('alice')).single;
      await store.save('alice', data('second'), existing: local);
      final changes = await store.changes('alice');
      expect(changes.first, original);
      expect(changes.map((e) => e['expected_version']), [0, 1]);
      expect(changes.map((e) => e['data']['text']), ['first', 'second']);
      expect(await store.changes('alice'), changes);
      await store.acceptSync('alice', {
        'results': [
          {
            'entry_id': local['id'],
            'mutation_id': original['mutation_id'],
            'status': 'applied',
            'version': 1,
          },
        ],
        'changes': [
          {
            'id': local['id'],
            'version': 1,
            'deleted': false,
            'data': data('first'),
            'analysis': null,
          },
        ],
        'cursor': 1,
      });
      local = (await store.entries('alice')).single;
      expect(local['data']['text'], 'second');
      expect(local['pending'], 1);
      expect(local['version'], 1);
      await store.save('alice', data('third'), existing: local);
      expect((await store.changes('alice')).last['expected_version'], 2);
    },
  );
  test(
    'Deleting an offline create queues its tombstone after the create',
    () async {
      final store = await testStore();
      addTearDown(store.db.close);
      await store.key('alice');
      await store.save('alice', data('first'));
      final entry = (await store.entries('alice')).single;
      await store.remove('alice', entry);
      expect(await store.entries('alice'), isEmpty);
      final changes = await store.changes('alice');
      expect(changes.map((e) => e['operation']), ['create', 'delete']);
      expect(changes.last['expected_version'], 1);
    },
  );
  test('Conflicts preserve local text until explicit resolution; erasure removes keys', () async {
    final store = await testStore();
    addTearDown(store.db.close);
    await store.key('alice');
    await store.save('alice', data('local'));
    final entry = (await store.entries('alice')).single;
    final remote = {
      'id': entry['id'],
      'data': data('remote'),
      'version': 3,
      'deleted': false,
      'analysis': null,
    };
    await store.acceptSync('alice', {
      'results': [
        {
          'entry_id': entry['id'],
          'mutation_id': entry['mutation'],
          'status': 'rejected',
        },
      ],
      'changes': [remote],
      'cursor': 3,
    });
    expect((await store.entries('alice')).single['data']['text'], 'local');
    expect((await store.entries('alice')).single['conflict'], 1);
    await store.adoptRemote('alice', remote);
    expect((await store.entries('alice')).single['data']['text'], 'remote');
    expect(await store.changes('alice'), isEmpty);
    await store.erase('alice');
    expect(await store.entries('alice'), isEmpty);
    expect(await store.vault.read('journal_key_alice'), isNull);
  });
}
