import 'dart:convert';

import 'package:collection/collection.dart';

import 'package:cryptography/cryptography.dart';
import 'package:flutter_secure_storage/flutter_secure_storage.dart';
import 'package:path/path.dart' as path;
import 'package:sqflite/sqflite.dart';
import 'package:uuid/uuid.dart';

abstract class KeyVault {
  Future<String?> read(String key);
  Future<void> write(String key, String value);
  Future<void> remove(String key);
}

class SecureVault implements KeyVault {
  final FlutterSecureStorage storage = const FlutterSecureStorage();
  @override
  Future<String?> read(String key) => storage.read(key: key);
  @override
  Future<void> write(String key, String value) =>
      storage.write(key: key, value: value);
  @override
  Future<void> remove(String key) => storage.delete(key: key);
}

/// SQLite holds encrypted payloads. IDs, ownership and sync metadata stay visible.
class JournalStore {
  static const newEntryDraftId = 'new-entry';
  final Database db;
  final KeyVault vault;
  final AesGcm algorithm = AesGcm.with256bits();
  JournalStore(this.db, this.vault);
  static Future<JournalStore> open(KeyVault vault) async {
    final db = await openDatabase(
      path.join(await getDatabasesPath(), 'ressenti.db'),
      version: 2,
      onCreate: (db, version) async {
        await createSchema(db);
      },
      onUpgrade: (db, oldVersion, newVersion) async {
        if (oldVersion < 2) await createDraftSchema(db);
      },
    );
    return JournalStore(db, vault);
  }

  static Future<void> createSchema(Database db) async {
    await db.execute(
      'CREATE TABLE entries (id TEXT PRIMARY KEY, owner TEXT NOT NULL, payload TEXT NOT NULL, version INTEGER NOT NULL, pending INTEGER NOT NULL, deleted INTEGER NOT NULL, mutation TEXT, conflict INTEGER NOT NULL DEFAULT 0)',
    );
    await db.execute('CREATE INDEX entries_owner ON entries(owner)');
    await db.execute(
      'CREATE TABLE cursors (owner TEXT PRIMARY KEY, revision INTEGER NOT NULL)',
    );
    await db.execute(
      'CREATE TABLE outbox (seq INTEGER PRIMARY KEY AUTOINCREMENT, owner TEXT NOT NULL, entry_id TEXT NOT NULL, mutation_id TEXT UNIQUE NOT NULL, payload TEXT NOT NULL)',
    );
    await createDraftSchema(db);
  }

  static Future<void> createDraftSchema(Database db) => db.execute(
    'CREATE TABLE IF NOT EXISTS drafts (owner TEXT NOT NULL, id TEXT NOT NULL, payload TEXT NOT NULL, PRIMARY KEY(owner,id))',
  );

  Future<void> saveDraft(
    String owner,
    String id,
    Map<String, dynamic> data,
  ) async {
    await db.insert('drafts', {
      'owner': owner,
      'id': id,
      'payload': await seal(owner, data),
    }, conflictAlgorithm: ConflictAlgorithm.replace);
  }

  Future<Map<String, dynamic>?> readDraft(String owner, String id) async {
    final rows = await db.query(
      'drafts',
      where: 'owner=? AND id=?',
      whereArgs: [owner, id],
    );
    return rows.isEmpty
        ? null
        : unseal(owner, rows.single['payload'] as String);
  }

  Future<void> deleteDraft(String owner, String id) =>
      db.delete('drafts', where: 'owner=? AND id=?', whereArgs: [owner, id]);

  static String photoKey(String entryId) => 'photo:$entryId';

  Future<void> savePhoto(String owner, String entryId, List<int> bytes) async {
    if (bytes.isEmpty || bytes.length > 1024 * 1024) {
      throw ArgumentError('Photo size outside the supported range');
    }
    final payload = await seal(owner, {'image': base64Encode(bytes)});
    await db.transaction((tx) async {
      final entry = await tx.query(
        'entries',
        columns: ['id'],
        where: 'owner=? AND id=? AND deleted=0',
        whereArgs: [owner, entryId],
        limit: 1,
      );
      if (entry.isEmpty) throw StateError('Entry no longer exists');
      await tx.insert('drafts', {
        'owner': owner,
        'id': photoKey(entryId),
        'payload': payload,
      }, conflictAlgorithm: ConflictAlgorithm.replace);
    });
  }

  Future<SecretKey> key(String owner) async {
    final name = 'journal_key_$owner';
    var encoded = await vault.read(name);
    if (encoded == null) {
      encoded = base64Encode(
        await (await algorithm.newSecretKey()).extractBytes(),
      );
      await vault.write(name, encoded);
    }
    return SecretKey(base64Decode(encoded));
  }

  Future<String> seal(String owner, Map<String, dynamic> data) async {
    final box = await algorithm.encrypt(
      utf8.encode(jsonEncode(data)),
      secretKey: await key(owner),
      aad: utf8.encode(owner),
    );
    return jsonEncode({
      'nonce': base64Encode(box.nonce),
      'cipher': base64Encode(box.cipherText),
      'mac': base64Encode(box.mac.bytes),
    });
  }

  Future<Map<String, dynamic>> unseal(String owner, String payload) async {
    final data = jsonDecode(payload);
    final box = SecretBox(
      base64Decode(data['cipher']),
      nonce: base64Decode(data['nonce']),
      mac: Mac(base64Decode(data['mac'])),
    );
    return Map<String, dynamic>.from(
      jsonDecode(
        utf8.decode(
          await algorithm.decrypt(
            box,
            secretKey: await key(owner),
            aad: utf8.encode(owner),
          ),
        ),
      ),
    );
  }

  Future<List<Map<String, dynamic>>> entries(
    String owner, {
    bool pending = false,
  }) async {
    final rows = await db.query(
      'entries',
      where: pending
          ? 'owner=? AND pending=1'
          : 'owner=? AND (deleted=0 OR conflict=1)',
      whereArgs: [owner],
    );
    final result = <Map<String, dynamic>>[];
    for (final row in rows) {
      result.add(
        {...row, ...await unseal(owner, row['payload'] as String)}
          ..remove('payload'),
      );
    }
    result.sort(
      (a, b) => '${b['data']?['journal_date']}'.compareTo(
        '${a['data']?['journal_date']}',
      ),
    );
    return result;
  }

  Future<void> save(
    String owner,
    Map<String, dynamic> data, {
    Map<String, dynamic>? existing,
    bool clearNewEntryDraft = false,
  }) async {
    final id = existing?['id'] as String? ?? const Uuid().v4();
    final version = existing?['version'] as int? ?? 0;
    final queued = await db.query(
      'outbox',
      where: 'owner=? AND entry_id=?',
      whereArgs: [owner, id],
    );
    final expected = version + queued.length;
    final mutation = const Uuid().v4();
    final change = {
      'mutation_id': mutation,
      'entry_id': id,
      'operation': expected == 0 ? 'create' : 'update',
      'expected_version': expected,
      'data': data,
    };
    final encrypted = await seal(owner, {'data': data, 'analysis': null});
    final operation = await seal(owner, change);
    await db.transaction((tx) async {
      await tx.insert('entries', {
        'id': id,
        'owner': owner,
        'payload': encrypted,
        'version': version,
        'pending': 1,
        'deleted': 0,
        'mutation': mutation,
        'conflict': 0,
      }, conflictAlgorithm: ConflictAlgorithm.replace);
      await tx.insert('outbox', {
        'owner': owner,
        'entry_id': id,
        'mutation_id': mutation,
        'payload': operation,
      });
      if (clearNewEntryDraft) {
        await tx.delete(
          'drafts',
          where: 'owner=? AND id=?',
          whereArgs: [owner, newEntryDraftId],
        );
      }
    });
  }

  Future<void> setAnalysis(
    String owner,
    String id,
    Map<String, dynamic> result,
  ) => _updateAnalysisPayload(owner, id, (payload) {
    if (!_sameEstimate(payload['analysis'], result)) {
      payload.remove('analysis_feedback');
    }
    payload['analysis'] = result;
  });

  bool _sameEstimate(Object? first, Object? second) {
    if (first is! Map || second is! Map) return first == second;
    // Single-entry analysis requests get a fresh server-generated ID.
    final left = Map.of(first)..remove('entry_id');
    final right = Map.of(second)..remove('entry_id');
    return const DeepCollectionEquality().equals(left, right);
  }

  Future<void> setAnalysisFeedback(
    String owner,
    String id,
    Map<String, dynamic>? feedback,
  ) => _updateAnalysisPayload(owner, id, (payload) {
    if (feedback == null) {
      payload.remove('analysis_feedback');
    } else {
      if (payload['analysis'] is! Map) throw StateError('Analysis is missing');
      payload['analysis_feedback'] = feedback;
    }
  });

  Future<void> _updateAnalysisPayload(
    String owner,
    String id,
    void Function(Map<String, dynamic>) update,
  ) => db.transaction((tx) async {
    final row = (await tx.query(
      'entries',
      where: 'id=? AND owner=? AND deleted=0',
      whereArgs: [id, owner],
    )).single;
    final payload = await unseal(owner, row['payload'] as String);
    update(payload);
    await tx.update(
      'entries',
      {'payload': await seal(owner, payload)},
      where: 'id=? AND owner=?',
      whereArgs: [id, owner],
    );
  });

  Future<void> remove(String owner, Map<String, dynamic> entry) async {
    final queued = await db.query(
      'outbox',
      where: 'owner=? AND entry_id=?',
      whereArgs: [owner, entry['id']],
    );
    final expected = (entry['version'] as int) + queued.length;
    final mutation = const Uuid().v4();
    final encrypted = await seal(owner, {});
    final operation = await seal(owner, {
      'mutation_id': mutation,
      'entry_id': entry['id'],
      'operation': 'delete',
      'expected_version': expected,
    });
    await db.transaction((tx) async {
      await tx.delete(
        'drafts',
        where: 'owner=? AND id=?',
        whereArgs: [owner, photoKey(entry['id'] as String)],
      );
      await tx.update(
        'entries',
        {
          'payload': encrypted,
          'deleted': 1,
          'pending': 1,
          'mutation': mutation,
          'conflict': 0,
        },
        where: 'id=? AND owner=?',
        whereArgs: [entry['id'], owner],
      );
      await tx.insert('outbox', {
        'owner': owner,
        'entry_id': entry['id'],
        'mutation_id': mutation,
        'payload': operation,
      });
    });
  }

  Future<List<Map<String, dynamic>>> changes(String owner) async {
    final rows = await db.query(
      'outbox',
      where: 'owner=?',
      whereArgs: [owner],
      orderBy: 'seq',
      limit: 100,
    );
    return Future.wait(
      rows.map((row) => unseal(owner, row['payload'] as String)),
    );
  }

  Future<int> cursor(String owner) async =>
      (await db.query(
            'cursors',
            where: 'owner=?',
            whereArgs: [owner],
          )).firstOrNull?['revision']
          as int? ??
      0;
  Future<void> acceptSync(String owner, Map<String, dynamic> response) async {
    await db.transaction((tx) async {
      for (final result in response['results'] as List) {
        final row = (await tx.query(
          'entries',
          where: 'id=? AND owner=?',
          whereArgs: [result['entry_id'], owner],
        )).firstOrNull;
        if (row == null) continue;
        if (result['status'] == 'applied') {
          await tx.delete(
            'outbox',
            where: 'owner=? AND mutation_id=?',
            whereArgs: [owner, result['mutation_id']],
          );
          final remaining = await tx.query(
            'outbox',
            where: 'owner=? AND entry_id=?',
            whereArgs: [owner, result['entry_id']],
          );
          await tx.update(
            'entries',
            {
              'version': result['version'],
              'pending': remaining.isEmpty ? 0 : 1,
              'conflict': 0,
            },
            where: 'id=? AND owner=?',
            whereArgs: [result['entry_id'], owner],
          );
        } else {
          await tx.update(
            'entries',
            {'conflict': 1},
            where: 'id=? AND owner=?',
            whereArgs: [result['entry_id'], owner],
          );
        }
      }
      for (final change in response['changes'] as List) {
        final row = (await tx.query(
          'entries',
          where: 'id=? AND owner=?',
          whereArgs: [change['id'], owner],
        )).firstOrNull;
        if (row != null && row['pending'] == 1) continue;
        if (change['deleted'] == true) {
          await tx.delete(
            'drafts',
            where: 'owner=? AND id=?',
            whereArgs: [owner, photoKey(change['id'] as String)],
          );
        }
        final previous = row == null
            ? null
            : await unseal(owner, row['payload'] as String);
        final unchanged =
            previous != null &&
            const DeepCollectionEquality().equals(
              previous['data'],
              change['data'],
            );
        final analysis =
            change['analysis'] ?? (unchanged ? previous['analysis'] : null);
        await tx.insert('entries', {
          'id': change['id'],
          'owner': owner,
          'payload': await seal(owner, {
            'data': change['data'],
            'analysis': analysis,
            if (unchanged &&
                previous['analysis_feedback'] != null &&
                _sameEstimate(analysis, previous['analysis']))
              'analysis_feedback': previous['analysis_feedback'],
          }),
          'version': change['version'],
          'deleted': change['deleted'] == true ? 1 : 0,
          'pending': 0,
          'mutation': null,
          'conflict': 0,
        }, conflictAlgorithm: ConflictAlgorithm.replace);
      }
      await tx.insert('cursors', {
        'owner': owner,
        'revision': response['cursor'],
      }, conflictAlgorithm: ConflictAlgorithm.replace);
    });
  }

  Future<void> adoptRemote(String owner, Map<String, dynamic> remote) async {
    // Explicit conflict resolution discards the local version only after review.
    await db.update(
      'entries',
      {'pending': 0},
      where: 'id=? AND owner=?',
      whereArgs: [remote['id'], owner],
    );
    await db.delete(
      'outbox',
      where: 'owner=? AND entry_id=?',
      whereArgs: [owner, remote['id']],
    );
    await acceptSync(owner, {
      'results': [],
      'changes': [remote],
      'cursor': await cursor(owner),
    });
  }

  Future<void> erase(String owner) async {
    await db.delete('drafts', where: 'owner=?', whereArgs: [owner]);
    await db.delete('entries', where: 'owner=?', whereArgs: [owner]);
    await db.delete('cursors', where: 'owner=?', whereArgs: [owner]);
    await db.delete('outbox', where: 'owner=?', whereArgs: [owner]);
    await vault.remove('journal_key_$owner');
  }
}
