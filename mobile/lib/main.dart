import 'dart:convert';

import 'package:flutter/foundation.dart';
import 'package:material_ui/material_ui.dart';

import 'api.dart';
import 'controller.dart';
import 'store.dart';
import 'words.dart';
import 'editor.dart';

Future<void> main() async {
  WidgetsFlutterBinding.ensureInitialized();
  if (kIsWeb ||
      !{
        TargetPlatform.android,
        TargetPlatform.iOS,
      }.contains(defaultTargetPlatform)) {
    runApp(
      MaterialApp(
        home: Scaffold(body: Center(child: Text(tr('fr', 'unsupported')))),
      ),
    );
    return;
  }
  final vault = SecureVault();
  final controller = JournalController(
    await JournalStore.open(vault),
    JournalApi(),
    vault,
  );
  await controller.restore();
  runApp(RessentiApp(controller: controller));
}

class RessentiApp extends StatelessWidget {
  final JournalController controller;
  const RessentiApp({super.key, required this.controller});
  @override
  Widget build(BuildContext context) => ListenableBuilder(
    listenable: controller,
    builder: (context, child) => MaterialApp(
      title: 'Ressenti',
      debugShowCheckedModeBanner: false,
      locale: Locale(controller.language),
      supportedLocales: const [Locale('fr'), Locale('en'), Locale('ar')],
      localizationsDelegates: GlobalMaterialLocalizations.delegates,
      theme: ThemeData(
        useMaterial3: true,
        colorScheme: ColorScheme.fromSeed(seedColor: const Color(0xff25675f)),
        scaffoldBackgroundColor: const Color(0xfff7f6f1),
        inputDecorationTheme: const InputDecorationTheme(
          border: OutlineInputBorder(),
        ),
      ),
      home: Home(controller: controller),
    ),
  );
}

class Home extends StatefulWidget {
  final JournalController controller;
  const Home({super.key, required this.controller});
  @override
  State<Home> createState() => _HomeState();
}

class _HomeState extends State<Home> {
  JournalController get c => widget.controller;
  String t(String key) => tr(c.language, key);
  int tab = 0;
  bool busy = false, register = false;
  String filter = '';
  final email = TextEditingController(),
      password = TextEditingController(),
      name = TextEditingController(),
      question = TextEditingController();
  DateTime start = DateTime.now().subtract(const Duration(days: 6)),
      end = DateTime.now();
  Map<String, dynamic>? reviewResult, answer;
  @override
  void dispose() {
    email.dispose();
    password.dispose();
    name.dispose();
    question.dispose();
    super.dispose();
  }

  Future<void> work(Future<void> Function() action) async {
    if (busy) return;
    setState(() => busy = true);
    try {
      await action();
    } catch (error) {
      if (mounted) {
        final code = error is ApiFailure ? error.code : 'error';
        ScaffoldMessenger.of(context).showSnackBar(
          SnackBar(content: Text(t(words.containsKey(code) ? code : 'error'))),
        );
      }
    } finally {
      if (mounted) setState(() => busy = false);
    }
  }

  Widget languagePicker() => DropdownButton<String>(
    value: c.language,
    items: const [
      DropdownMenuItem(value: 'fr', child: Text('Français')),
      DropdownMenuItem(value: 'en', child: Text('English')),
      DropdownMenuItem(value: 'ar', child: Text('العربية')),
    ],
    onChanged: busy ? null : (value) => work(() => c.setLanguage(value!)),
  );
  Widget panel(Widget child) => Card(
    margin: const EdgeInsets.only(bottom: 16),
    child: Padding(padding: const EdgeInsets.all(20), child: child),
  );
  @override
  Widget build(BuildContext context) {
    final logged = c.user != null;
    final labels = ['journal', 'trends', 'review', 'settings'];
    return Scaffold(
      appBar: AppBar(
        title: Text(t(logged ? labels[tab] : 'app')),
        actions: [
          Padding(
            padding: const EdgeInsetsDirectional.only(end: 16),
            child: languagePicker(),
          ),
        ],
      ),
      body: Column(
        children: [
          if (busy) const LinearProgressIndicator(),
          Expanded(
            child: Center(
              child: ConstrainedBox(
                constraints: const BoxConstraints(maxWidth: 860),
                child: logged
                    ? switch (tab) {
                        0 => journal(),
                        1 => trends(),
                        2 => review(),
                        _ => settings(),
                      }
                    : login(),
              ),
            ),
          ),
        ],
      ),
      floatingActionButton: logged && tab == 0
          ? FloatingActionButton.extended(
              onPressed: busy ? null : () => edit(),
              icon: const Icon(Icons.edit_outlined),
              label: Text(t('new')),
            )
          : null,
      bottomNavigationBar: logged
          ? NavigationBar(
              selectedIndex: tab,
              onDestinationSelected: busy
                  ? null
                  : (value) => setState(() => tab = value),
              destinations: [
                for (final (i, icon) in [
                  Icons.book_outlined,
                  Icons.insights_outlined,
                  Icons.auto_stories_outlined,
                  Icons.tune,
                ].indexed)
                  NavigationDestination(icon: Icon(icon), label: t(labels[i])),
              ],
            )
          : null,
    );
  }

  Widget login() => ListView(
    padding: const EdgeInsets.all(24),
    children: [
      const SizedBox(height: 36),
      Icon(
        Icons.spa_outlined,
        size: 64,
        color: Theme.of(context).colorScheme.primary,
      ),
      const SizedBox(height: 20),
      Text(
        t('tagline'),
        style: Theme.of(context).textTheme.headlineSmall,
        textAlign: TextAlign.center,
      ),
      const SizedBox(height: 32),
      panel(
        Column(
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            if (register) ...[
              TextField(
                controller: name,
                decoration: InputDecoration(labelText: t('name')),
                maxLength: 80,
              ),
              const SizedBox(height: 16),
            ],
            TextField(
              controller: email,
              keyboardType: TextInputType.emailAddress,
              autocorrect: false,
              decoration: InputDecoration(labelText: t('email')),
            ),
            const SizedBox(height: 16),
            TextField(
              controller: password,
              obscureText: true,
              enableSuggestions: false,
              autocorrect: false,
              decoration: InputDecoration(labelText: t('password')),
            ),
            const SizedBox(height: 24),
            FilledButton(
              onPressed: busy
                  ? null
                  : () => work(() async {
                      await c.authenticate(
                        email.text.trim(),
                        password.text,
                        name.text.trim(),
                        register,
                      );
                      password.clear();
                      reviewResult = null;
                      answer = null;
                    }),
              child: Text(t(register ? 'register' : 'login')),
            ),
            TextButton(
              onPressed: busy
                  ? null
                  : () => setState(() => register = !register),
              child: Text(t(register ? 'login' : 'register')),
            ),
          ],
        ),
      ),
      Text(t('privacy')),
    ],
  );
  Widget journal() {
    final rows = c.entries
        .where(
          (e) =>
              filter.isEmpty ||
              jsonEncode(e['data'])
                  .toLowerCase()
                  .contains(filter.toLowerCase()),
        )
        .toList();
    return ListView(
      padding: const EdgeInsets.fromLTRB(20, 12, 20, 100),
      children: [
        Text(
          '${t('app')}, ${c.user!['display_name']}',
          style: Theme.of(context).textTheme.headlineSmall,
        ),
        const SizedBox(height: 16),
        TextField(
          decoration: InputDecoration(
            prefixIcon: const Icon(Icons.search),
            hintText: t('search'),
          ),
          onChanged: (value) => setState(() => filter = value),
        ),
        const SizedBox(height: 16),
        if (rows.isEmpty) panel(Text(t('empty'))),
        for (final entry in rows) panel(entryCard(entry)),
      ],
    );
  }

  Widget entryCard(Map<String, dynamic> entry) {
    if (entry['deleted'] == 1) {
      return Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Text(t('delete')),
          Text(t('conflict')),
          TextButton(
            onPressed: busy ? null : () => work(() => c.resolve(entry, false)),
            child: Text(t('remote')),
          ),
        ],
      );
    }
    final data = entry['data'] as Map;
    final analysis = entry['analysis'] as Map?;
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Row(
          children: [
            Expanded(
              child: Text(
                data['title'].toString().isEmpty
                    ? data['journal_date']
                    : data['title'],
                style: Theme.of(context).textTheme.titleLarge,
              ),
            ),
            if (data['self_rating'] != null)
              Chip(label: Text('${data['self_rating']}/5')),
          ],
        ),
        Text(data['journal_date']),
        const SizedBox(height: 10),
        Text(data['text'], maxLines: 5, overflow: TextOverflow.ellipsis),
        const SizedBox(height: 10),
        Wrap(
          spacing: 6,
          children: [
            for (final tag in data['tags'] ?? []) Chip(label: Text('#$tag')),
          ],
        ),
        Text(
          t(entry['pending'] == 1 ? 'local' : 'synced'),
          style: Theme.of(context).textTheme.labelMedium,
        ),
        if (entry['conflict'] == 1) ...[
          Text(t('conflict')),
          Wrap(
            children: [
              TextButton(
                onPressed: busy
                    ? null
                    : () => work(() => c.resolve(entry, false)),
                child: Text(t('remote')),
              ),
              TextButton(
                onPressed: busy
                    ? null
                    : () => work(() => c.resolve(entry, true)),
                child: Text(t('localCopy')),
              ),
            ],
          ),
        ],
        if (analysis != null) ...[
          const Divider(),
          Text(t('aiNotice')),
          if (analysis['status'] == 'abstained') Text(t('emotionAbstained')),
          if (analysis['context_truncated'] == true) Text(t('truncated')),
          if ((analysis['unsupported_for_validated_display'] as List? ?? [])
              .isNotEmpty)
            Text(t('limitedSupport')),
          if (data['language'] == 'ar') Text(t('arabicSupport')),
          if (analysis['status'] != 'abstained' && analysis['scores'] is Map)
            Wrap(
              spacing: 8,
              children: [
                for (final score in (analysis['scores'] as Map).entries)
                  if (!(analysis['unsupported_for_validated_display']
                              as List? ??
                          [])
                      .contains(score.key))
                    Chip(
                      label: Text(
                        '${t(score.key)} ${(score.value as num).toStringAsFixed(2)}',
                      ),
                    ),
              ],
            ),
        ],
        Wrap(
          spacing: 4,
          children: [
            TextButton.icon(
              onPressed: busy ? null : () => edit(entry),
              icon: const Icon(Icons.edit_outlined),
              label: Text(t('edit')),
            ),
            TextButton.icon(
              onPressed: busy ? null : () => work(() => c.analyzeEntry(entry)),
              icon: const Icon(Icons.psychology_outlined),
              label: Text(t('analyze')),
            ),
            IconButton(
              tooltip: t('delete'),
              onPressed: busy
                  ? null
                  : () => work(() async {
                      if (await confirm(t('delete'))) {
                        await c.store.remove(c.owner, entry);
                        await c.reload();
                      }
                    }),
              icon: const Icon(Icons.delete_outline),
            ),
          ],
        ),
      ],
    );
  }

  Future<bool> confirm(String title) async =>
      await showDialog<bool>(
        context: context,
        builder: (context) => AlertDialog(
          title: Text(title),
          actions: [
            TextButton(
              onPressed: () => Navigator.pop(context, false),
              child: Text(t('cancel')),
            ),
            FilledButton(
              onPressed: () => Navigator.pop(context, true),
              child: Text(t('confirm')),
            ),
          ],
        ),
      ) ??
      false;
  Future<void> edit([Map<String, dynamic>? entry]) async {
    final saved = await Navigator.of(context).push<bool>(
      MaterialPageRoute(
        builder: (context) => EntryEditor(controller: c, entry: entry),
      ),
    );
    if (saved == true) await c.reload();
  }

  Widget trends() {
    final weekly = <String, List<Map<String, dynamic>>>{};
    for (final row in c.entries.where((entry) => entry['deleted'] != 1)) {
      final day = DateTime.parse(row['data']['journal_date']);
      final monday = day
          .subtract(Duration(days: day.weekday - 1))
          .toIso8601String()
          .substring(0, 10);
      (weekly[monday] ??= []).add(row);
    }
    final keys = weekly.keys.toList()..sort((a, b) => b.compareTo(a));
    return ListView(
      padding: const EdgeInsets.all(20),
      children: [
        panel(Text(t('aiNotice'))),
        for (final key in keys)
          panel(
            Builder(
              builder: (context) {
                final rows = weekly[key]!;
                final ratings = rows
                    .map((e) => e['data']['self_rating'])
                    .whereType<num>()
                    .toList();
                final average = ratings.isEmpty
                    ? null
                    : ratings.reduce((a, b) => a + b) / ratings.length;
                return Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text(key, style: Theme.of(context).textTheme.titleLarge),
                    const SizedBox(height: 8),
                    Text('${t('count')}: ${rows.length}'),
                    Text(
                      '${t('average')}: ${average?.toStringAsFixed(1) ?? t('none')} / 5',
                    ),
                    if (average != null)
                      LinearProgressIndicator(
                        value: (average - 1) / 4,
                        minHeight: 10,
                      ),
                    const SizedBox(height: 12),
                    Text(t('usage')),
                  ],
                );
              },
            ),
          ),
        if (keys.isEmpty) Text(t('empty')),
      ],
    );
  }

  Map<String, dynamic> get period => {
    'start': start.toIso8601String().substring(0, 10),
    'end': end.toIso8601String().substring(0, 10),
  };
  Widget review() => ListView(
    padding: const EdgeInsets.all(20),
    children: [
      panel(
        Column(
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            Text(t('period')),
            TextButton.icon(
              icon: const Icon(Icons.date_range),
              label: Text('${period['start']} → ${period['end']}'),
              onPressed: busy
                  ? null
                  : () async {
                      final range = await showDateRangePicker(
                        context: context,
                        firstDate: DateTime(2020),
                        lastDate: DateTime.now(),
                        initialDateRange: DateTimeRange(start: start, end: end),
                      );
                      if (range != null) {
                        setState(() {
                          start = range.start;
                          end = range.end;
                        });
                      }
                    },
            ),
            Text(t('aiNotice')),
            const SizedBox(height: 16),
            FilledButton(
              onPressed: busy
                  ? null
                  : () => work(() async {
                      await c.synchronize();
                      reviewResult = await c.api.request(
                        'POST',
                        '/review',
                        period,
                      );
                    }),
              child: Text(t('runReview')),
            ),
          ],
        ),
      ),
      if (reviewResult != null)
        panel(
          Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Text(t('themes'), style: Theme.of(context).textTheme.titleLarge),
              Wrap(
                spacing: 8,
                children: [
                  for (final theme
                      in ((reviewResult!['review']?['theme_entry_counts']
                                  as Map?) ??
                              {})
                          .entries)
                    Chip(label: Text('${t(theme.key)} · ${theme.value}')),
                ],
              ),
              const SizedBox(height: 16),
              Text(
                t('excerpts'),
                style: Theme.of(context).textTheme.titleLarge,
              ),
              for (final excerpt in reviewResult!['review']?['excerpts'] ?? [])
                Padding(
                  padding: const EdgeInsets.symmetric(vertical: 8),
                  child: SelectableText('« ${excerpt['quote']} »'),
                ),
              Text(t('topicNotice')),
            ],
          ),
        ),
      panel(
        Column(
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            TextField(
              controller: question,
              maxLength: 2000,
              maxLines: 3,
              decoration: InputDecoration(labelText: t('question')),
            ),
            FilledButton(
              onPressed: busy
                  ? null
                  : () => work(() async {
                      await c.synchronize();
                      answer = await c.api.request('POST', '/assistant', {
                        'query': question.text,
                        'language': c.language,
                        'period': period,
                      });
                    }),
              child: Text(t('ask')),
            ),
          ],
        ),
      ),
      if (answer != null)
        panel(
          SelectableText(
            '${answer!['answer'] ?? answer!['message'] ?? t('abstained')}',
          ),
        ),
    ],
  );
  Widget settings() => ListView(
    padding: const EdgeInsets.all(20),
    children: [
      panel(
        Column(
          children: [
            SwitchListTile(
              contentPadding: EdgeInsets.zero,
              title: Text(t('syncConsent')),
              subtitle: Text(t('syncInfo')),
              value: c.backup,
              onChanged: busy
                  ? null
                  : (value) => work(
                      () => c.consent(analysis: c.analysis, sync: value),
                    ),
            ),
            SwitchListTile(
              contentPadding: EdgeInsets.zero,
              title: Text(t('aiConsent')),
              subtitle: Text(t('aiInfo')),
              value: c.analysis,
              onChanged: busy
                  ? null
                  : (value) =>
                        work(() => c.consent(analysis: value, sync: c.backup)),
            ),
            const Divider(),
            Text(t('privacy')),
            const SizedBox(height: 16),
            FilledButton.icon(
              onPressed: busy ? null : () => work(c.synchronize),
              icon: const Icon(Icons.sync),
              label: Text(t('sync')),
            ),
          ],
        ),
      ),
      panel(
        Column(
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            OutlinedButton(
              onPressed: busy ? null : () => showExport(),
              child: Text(t('export')),
            ),
            OutlinedButton(
              onPressed: busy
                  ? null
                  : () => work(() async {
                      await c.logout();
                      question.clear();
                      reviewResult = null;
                      answer = null;
                      filter = '';
                      tab = 0;
                    }),
              child: Text(t('logout')),
            ),
            TextButton(onPressed: busy ? null : erase, child: Text(t('erase'))),
          ],
        ),
      ),
    ],
  );
  Future<void> showExport() async {
    final payload = const JsonEncoder.withIndent('  ').convert(c.localExport());
    await showDialog<void>(
      context: context,
      builder: (context) => AlertDialog(
        title: Text(t('export')),
        content: SizedBox(
          width: 700,
          child: SingleChildScrollView(
            child: Column(
              children: [Text(t('exportInfo')), SelectableText(payload)],
            ),
          ),
        ),
        actions: [
          TextButton(
            onPressed: () => Navigator.pop(context),
            child: Text(t('cancel')),
          ),
        ],
      ),
    );
  }

  Future<void> erase() async {
    final field = TextEditingController();
    final yes = await showDialog<bool>(
      context: context,
      builder: (context) => AlertDialog(
        title: Text(t('erase')),
        content: Column(
          mainAxisSize: MainAxisSize.min,
          children: [
            Text(t('eraseInfo')),
            const SizedBox(height: 16),
            TextField(
              controller: field,
              obscureText: true,
              decoration: InputDecoration(labelText: t('password')),
            ),
          ],
        ),
        actions: [
          TextButton(
            onPressed: () => Navigator.pop(context, false),
            child: Text(t('cancel')),
          ),
          FilledButton(
            onPressed: () => Navigator.pop(context, true),
            child: Text(t('confirm')),
          ),
        ],
      ),
    );
    if (yes == true) {
      await work(() async {
        await c.erase(field.text);
        reviewResult = null;
        answer = null;
        question.clear();
        filter = '';
        tab = 0;
      });
    }
    field.dispose();
  }
}
