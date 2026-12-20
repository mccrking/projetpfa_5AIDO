import 'dart:convert';

import 'package:flutter/foundation.dart';
import 'package:local_auth/local_auth.dart';
import 'package:uuid/uuid.dart';

import 'api.dart';
import 'personalized_emotions.dart';
import 'store.dart';

class JournalController extends ChangeNotifier {
  final JournalStore store;
  final JournalApi api;
  final KeyVault vault;
  Map<String, dynamic>? user;
  List<Map<String, dynamic>> entries = [];
  String language = 'fr';
  bool darkMode = false;
  bool deviceLock = false;
  String? _personalizationGeneration;
  final localAuth = LocalAuthentication();
  bool busy = false;
  JournalController(this.store, this.api, this.vault);
  String get owner => user!['id'] as String;
  bool get analysis => user?['analysis_enabled'] == true;
  bool get backup => user?['sync_enabled'] == true;
  bool get personalization => _personalizationGeneration != null;
  int get pendingCount =>
      entries.where((entry) => entry['pending'] == 1).length;
  Future<void> restore() async {
    language = await vault.read('language') ?? 'fr';
    darkMode = await vault.read('dark_mode') == 'true';
    deviceLock = await vault.read('device_lock') == 'true';
    final raw = await vault.read('session');
    if (raw != null) {
      final session = jsonDecode(raw);
      user = Map<String, dynamic>.from(session['user']);
      api.token = session['token'];
      await store.key(owner);
      _personalizationGeneration = await vault.read(_personalizationKey(owner));
      await reload();
    }
  }

  Future<void> persist() async {
    await vault.write('language', language);
    if (user != null) {
      await vault.write(
        'session',
        jsonEncode({'user': user, 'token': api.token}),
      );
    }
    notifyListeners();
  }

  Future<void> authenticate(
    String email,
    String password,
    String name,
    bool register,
  ) async {
    final result = await api.request(
      'POST',
      register ? '/auth/register' : '/auth/login',
      {
        'email': email,
        'password': password,
        if (register) 'display_name': name,
        if (register) 'language': language,
      },
    );
    user = Map<String, dynamic>.from(result['user']);
    api.token = result['access_token'];
    language = user!['language'];
    await store.key(owner);
    _personalizationGeneration = await vault.read(_personalizationKey(owner));
    await persist();
    await reload();
  }

  Future<void> setLanguage(String value) async {
    language = value;
    await persist();
  }

  Future<void> setDarkMode(bool value) async {
    await vault.write('dark_mode', '$value');
    darkMode = value;
    notifyListeners();
  }

  Future<void> setDeviceLock(bool value, String reason) async {
    if (!await localAuth.isDeviceSupported()) {
      throw StateError('Device authentication is unavailable');
    }
    if (!await localAuth.authenticate(localizedReason: reason)) return;
    await vault.write('device_lock', '$value');
    deviceLock = value;
    notifyListeners();
  }

  Future<void> reload() async {
    entries = await store.entries(owner);
    notifyListeners();
  }

  static String _personalizationKey(String owner) =>
      'personalization_generation_$owner';

  Future<void> setPersonalization(bool value) async {
    final account = owner;
    final key = _personalizationKey(account);
    final generation = value ? const Uuid().v4() : null;
    if (generation == null) {
      await vault.remove(key);
    } else {
      await vault.write(key, generation);
    }
    if (user?['id'] != account) return;
    _personalizationGeneration = generation;
    notifyListeners();
  }

  Future<void> recordAnalysisFeedback(
    String entryId,
    Map<String, dynamic>? feedback,
  ) async {
    final generation = _personalizationGeneration;
    await store.setAnalysisFeedback(
      owner,
      entryId,
      feedback == null
          ? null
          : {
              ...feedback,
              'personalization_generation': ?generation,
            },
    );
    await reload();
  }

  ({String feeling, int examples})? personalFeeling(Map entry) {
    final generation = _personalizationGeneration;
    return generation == null
        ? null
        : suggestPersonalFeeling(entry, entries, generation);
  }

  Future<void> consent({required bool analysis, required bool sync}) async {
    user = await api.request('PUT', '/me/consents', {
      'analysis_enabled': analysis,
      'sync_enabled': sync,
    });
    await persist();
  }

  Future<void> synchronize() async {
    if (!backup) throw const ApiFailure('sync_consent_required');
    for (var page = 0; page < 200; page++) {
      final pending = await store.changes(owner);
      final response = await api.request('POST', '/sync', {
        'after': await store.cursor(owner),
        'changes': pending,
      });
      await store.acceptSync(owner, response);
      final rejected = (response['results'] as List).any(
        (r) => r['status'] == 'rejected',
      );
      if (rejected) {
        await reload();
        throw const ApiFailure('conflict');
      }
      if (response['has_more'] != true &&
          (await store.changes(owner)).isEmpty) {
        await reload();
        return;
      }
    }
    await reload();
    throw const ApiFailure('connection_failed');
  }

  Future<void> analyzeEntry(Map<String, dynamic> entry) async {
    if (!analysis) throw const ApiFailure('analysis_consent_required');
    final result = await api.request(
      'POST',
      '/analysis',
      Map<String, dynamic>.from(entry['data']),
    );
    await store.setAnalysis(owner, entry['id'], result);
    await reload();
  }

  Future<void> resolve(Map<String, dynamic> entry, bool keepLocal) async {
    Map<String, dynamic> remote;
    try {
      remote = await api.request('GET', '/entries/${entry['id']}');
    } on ApiFailure catch (error) {
      if (error.code != 'not_found') rethrow;
      remote = {
        'id': entry['id'],
        'data': null,
        'analysis': null,
        'deleted': true,
        'version': entry['version'],
      };
    }
    if (keepLocal) {
      await store.save(owner, Map<String, dynamic>.from(entry['data']));
    }
    await store.adoptRemote(owner, remote);
    await reload();
  }

  Future<void> logout() async {
    try {
      await api.request('POST', '/auth/logout');
    } on ApiFailure {
      /* Clear this device even when offline. Server token expires after 12 h. */
    }
    await vault.remove('session');
    api.token = null;
    user = null;
    _personalizationGeneration = null;
    entries = [];
    notifyListeners();
  }

  Future<void> erase(String password) async {
    final account = owner;
    await api.request('DELETE', '/me', {'password': password});
    await store.erase(account);
    await vault.remove(_personalizationKey(account));
    await vault.remove('session');
    api.token = null;
    user = null;
    _personalizationGeneration = null;
    entries = [];
    notifyListeners();
  }

  Map<String, dynamic> localExport() => {
    'schema_version': 1,
    'user': user,
    'entries': entries,
  };
}
