import 'dart:async';
import 'dart:convert';

import 'package:flutter/foundation.dart';
import 'package:flutter/services.dart';
import 'package:material_ui/material_ui.dart';
import 'package:quick_actions/quick_actions.dart';

import 'api.dart';
import 'auth_view.dart';
import 'controller.dart';
import 'daily_reminder.dart';
import 'habits_view.dart';
import 'store.dart';
import 'words.dart';
import 'design.dart';
import 'editor.dart';
import 'entry_detail.dart';
import 'journal_view.dart';
import 'journal_lock.dart';
import 'review_view.dart';
import 'shares_view.dart';
import 'trends_view.dart';
import 'wellbeing_view.dart';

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
  runApp(RessentiApp(controller: controller, nativeShortcuts: true));
}

class RessentiApp extends StatelessWidget {
  final JournalController controller;
  final bool nativeShortcuts;
  const RessentiApp({
    super.key,
    required this.controller,
    this.nativeShortcuts = false,
  });
  @override
  Widget build(BuildContext context) => ListenableBuilder(
    listenable: controller,
    builder: (context, child) => MaterialApp(
      title: 'Ressenti',
      debugShowCheckedModeBanner: false,
      locale: Locale(controller.language),
      supportedLocales: const [Locale('fr'), Locale('en'), Locale('ar')],
      localizationsDelegates: GlobalMaterialLocalizations.delegates,
      theme: journalTheme(),
      darkTheme: journalDarkTheme(),
      themeMode: controller.darkMode ? ThemeMode.dark : ThemeMode.light,
      builder: (context, child) => JournalLock(
        enabled: controller.deviceLock && controller.user != null,
        language: controller.language,
        authenticate: () => controller.localAuth.authenticate(
          localizedReason: tr(controller.language, 'lockReason'),
        ),
        child: child!,
      ),
      home: Home(controller: controller, nativeShortcuts: nativeShortcuts),
    ),
  );
}

class Home extends StatefulWidget {
  final JournalController controller;
  final bool nativeShortcuts;
  const Home({
    super.key,
    required this.controller,
    this.nativeShortcuts = false,
  });
  @override
  State<Home> createState() => _HomeState();
}

class _HomeState extends State<Home> with SingleTickerProviderStateMixin {
  static const platformActions = MethodChannel('ma.pfa.ressenti/actions');
  JournalController get c => widget.controller;
  String t(String key) => tr(c.language, key);
  int tab = 0;
  bool busy = false;
  bool pendingShortcut = false;
  int? reminderMinutes;
  late final tabMotion = AnimationController(
    vsync: this,
    duration: const Duration(milliseconds: 270),
    value: 1,
  );
  late final tabSlide = tabMotion.drive(
    Tween(
      begin: const Offset(0, .016),
      end: Offset.zero,
    ).chain(CurveTween(curve: Curves.easeOutCubic)),
  );
  late final tabFade = tabMotion.drive(Tween(begin: .65, end: 1.0));

  @override
  void initState() {
    super.initState();
    unawaited(readReminder());
    if (widget.nativeShortcuts) unawaited(registerShortcuts());
  }

  Future<void> readReminder() async {
    final stored = await c.vault.read(DailyReminder.storageKey);
    if (mounted) setState(() => reminderMinutes = int.tryParse(stored ?? ''));
  }

  Future<void> registerShortcuts() async {
    try {
      const actions = QuickActions();
      await actions.initialize((type) {
        if (mounted && type == 'log_mood') {
          setState(() => pendingShortcut = true);
        }
      });
      await actions.setShortcutItems([
        ShortcutItem(type: 'log_mood', localizedTitle: t('quickCheckIn')),
      ]);
    } catch (_) {
      // The launcher may not support shortcuts.
    }
    if (mounted && defaultTargetPlatform == TargetPlatform.android) {
      platformActions.setMethodCallHandler((call) async {
        if (call.method == 'moodWidget') await consumeWidgetIntent();
      });
      await consumeWidgetIntent();
    }
  }

  Future<void> consumeWidgetIntent() async {
    if (await platformActions.invokeMethod<bool>('takeMoodWidget') == true &&
        mounted) {
      setState(() => pendingShortcut = true);
    }
  }

  Future<void> configureReminder() async {
    final selected = await showTimePicker(
      context: context,
      initialTime: TimeOfDay(
        hour: (reminderMinutes ?? 1200) ~/ 60,
        minute: (reminderMinutes ?? 1200) % 60,
      ),
    );
    if (!mounted || selected == null) return;
    await work(() async {
      if (!await dailyReminder.schedule(selected, c.language)) {
        if (mounted) notify(t('reminderDenied'));
        return;
      }
      await c.vault.write(
        DailyReminder.storageKey,
        '${selected.hour * 60 + selected.minute}',
      );
      await readReminder();
    });
  }

  @override
  void dispose() {
    if (widget.nativeShortcuts &&
        defaultTargetPlatform == TargetPlatform.android) {
      platformActions.setMethodCallHandler(null);
    }
    tabMotion.dispose();
    super.dispose();
  }

  Future<bool> work(Future<void> Function() action, {String? success}) async {
    if (busy) return false;
    setState(() => busy = true);
    try {
      await action();
      if (mounted && success != null) notify(t(success));
      return true;
    } catch (error) {
      if (mounted) {
        final code = error is ApiFailure ? error.code : 'error';
        final translated = t(code);
        notify(translated == code ? t('error') : translated);
      }
      return false;
    } finally {
      if (mounted) setState(() => busy = false);
    }
  }

  void notify(String message) {
    ScaffoldMessenger.of(context)
      ..hideCurrentSnackBar()
      ..showSnackBar(SnackBar(content: Text(message)));
  }

  void selectTab(int value) {
    if (tab == value) return;
    setState(() => tab = value);
    if (MediaQuery.disableAnimationsOf(context)) {
      tabMotion.value = 1;
    } else {
      tabMotion.forward(from: 0);
    }
  }

  void openPreferences() => selectTab(3);

  Future<void> edit(Map<String, dynamic> entry) => openEditor(entry: entry);

  void openWellbeing() => Navigator.of(context).push<void>(
    MaterialPageRoute(builder: (_) => WellbeingView(language: c.language)),
  );

  Future<void> openEditor({
    Map<String, dynamic>? entry,
    int? initialMood,
    bool gratitude = false,
  }) async {
    Map<String, dynamic>? draft;
    if (entry == null) {
      final loaded = await work(() async {
        draft = await c.store.readDraft(c.owner, JournalStore.newEntryDraftId);
      });
      if (!loaded || !mounted) return;
    }
    final saved = await Navigator.of(context).push<bool>(
      MaterialPageRoute(
        builder: (context) => EntryEditor(
          controller: c,
          entry: entry,
          initialMood: initialMood,
          gratitude: gratitude,
          initialDraft: draft,
        ),
      ),
    );
    if (!mounted || saved != true) return;
    await work(c.reload, success: 'savedNotice');
  }

  void openEntry(Map<String, dynamic> entry) =>
      openSource({'entry_id': entry['id']});

  void openSource(Map source) {
    final id = source['entry_id'];
    if (id is! String) return;
    Navigator.of(context).push<void>(
      MaterialPageRoute(
        builder: (context) => EntryDetail(
          controller: c,
          entryId: id,
          excerpt: source,
          run: work,
          onEdit: edit,
          onPreferences: () {
            Navigator.of(context).pop();
            openPreferences();
          },
        ),
      ),
    );
  }

  Future<void> resolveDeletion(Map<String, dynamic> entry) async {
    final confirmed = await showDialog<bool>(
      context: context,
      builder: (context) => AlertDialog(
        title: Text(t('conflict')),
        content: Text(t('conflictReview')),
        actions: [
          TextButton(
            onPressed: () => Navigator.pop(context, false),
            child: Text(t('cancel')),
          ),
          FilledButton(
            onPressed: () => Navigator.pop(context, true),
            child: Text(t('remote')),
          ),
        ],
      ),
    );
    if (confirmed == true && mounted) await work(() => c.resolve(entry, false));
  }

  Widget panel(Widget child) => Padding(
    padding: const EdgeInsets.only(bottom: 14),
    child: Surface(child: child),
  );

  @override
  Widget build(BuildContext context) {
    if (pendingShortcut && c.user != null && !busy) {
      pendingShortcut = false;
      WidgetsBinding.instance.addPostFrameCallback((_) {
        if (mounted && c.user != null) unawaited(openEditor());
      });
    }
    final logged = c.user != null;
    final sections = ['journal', 'trends', 'review', 'settings'];
    final icons = [
      (Icons.book_outlined, Icons.book_rounded),
      (Icons.bar_chart_outlined, Icons.bar_chart_rounded),
      (Icons.auto_stories_outlined, Icons.auto_stories_rounded),
      (Icons.tune_outlined, Icons.tune_rounded),
    ];
    return Scaffold(
      appBar: AppBar(
        title: Row(
          mainAxisSize: MainAxisSize.min,
          children: [
            Container(
              width: 34,
              height: 34,
              decoration: BoxDecoration(
                color: mint,
                borderRadius: BorderRadius.circular(11),
              ),
              child: const Icon(Icons.spa_outlined, size: 21, color: ink),
            ),
            const SizedBox(width: 10),
            Text(
              t('app'),
              style: const TextStyle(
                fontWeight: FontWeight.w700,
                letterSpacing: -.5,
              ),
            ),
          ],
        ),
        actions: [
          if (logged && c.backup)
            IconButton(
              tooltip: t('sync'),
              onPressed: busy
                  ? null
                  : () => work(c.synchronize, success: 'syncSuccess'),
              icon: const Icon(Icons.cloud_sync_outlined),
            ),
          PopupMenuButton<String>(
            tooltip: t('language'),
            enabled: !busy,
            icon: const Icon(Icons.language_rounded),
            onSelected: (language) => work(() => c.setLanguage(language)),
            itemBuilder: (context) => [
              for (final (id, label) in [
                ('fr', 'Français'),
                ('en', 'English'),
                ('ar', 'العربية'),
              ])
                CheckedPopupMenuItem(
                  value: id,
                  checked: c.language == id,
                  child: Text(label),
                ),
            ],
          ),
          const SizedBox(width: 8),
        ],
        bottom: PreferredSize(
          preferredSize: const Size.fromHeight(2),
          child: SizedBox(
            height: 2,
            child: busy ? const LinearProgressIndicator(minHeight: 2) : null,
          ),
        ),
      ),
      body: logged
          ? Center(
              child: ConstrainedBox(
                constraints: const BoxConstraints(maxWidth: 760),
                child: FadeTransition(
                  opacity: tabFade,
                  child: SlideTransition(
                    position: tabSlide,
                    child: IndexedStack(
                      key: ValueKey(c.owner),
                      index: tab,
                      children: [
                        JournalView(
                          controller: c,
                          busy: busy,
                          onWrite: (mood) => openEditor(initialMood: mood),
                          onGratitude: () => openEditor(gratitude: true),
                          onPause: openWellbeing,
                          onTrends: () => selectTab(1),
                          onOpen: openEntry,
                          onConflict: resolveDeletion,
                        ),
                        TrendsView(controller: c, onOpen: openEntry),
                        if (c.analysis && c.backup)
                          ReviewView(
                            controller: c,
                            busy: busy,
                            run: work,
                            onPreferences: openPreferences,
                            onSource: openSource,
                          )
                        else
                          ListView(
                            padding: const EdgeInsets.fromLTRB(20, 12, 20, 24),
                            children: [
                              SectionTitle(
                                t('reviewTitle'),
                                subtitle: t('reviewBody'),
                              ),
                              HintCard(
                                t('reviewPrerequisites'),
                                icon: Icons.shield_outlined,
                                action: TextButton(
                                  onPressed: openPreferences,
                                  child: Text(t('preferences')),
                                ),
                              ),
                            ],
                          ),
                        settings(),
                      ],
                    ),
                  ),
                ),
              ),
            )
          : AuthView(controller: c, busy: busy, run: work),
      bottomNavigationBar: logged
          ? NavigationBar(
              selectedIndex: tab,
              onDestinationSelected: busy ? null : selectTab,
              destinations: [
                for (final (i, (icon, selectedIcon)) in icons.indexed)
                  NavigationDestination(
                    icon: Icon(icon),
                    selectedIcon: Icon(selectedIcon),
                    label: t(sections[i]),
                  ),
              ],
            )
          : null,
    );
  }

  Future<void> resetPersonalization() async {
    final confirmed = await showDialog<bool>(
      context: context,
      builder: (context) => AlertDialog(
        title: Text(t('personalReset')),
        content: Text(t('personalResetInfo')),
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
    if (confirmed == true && mounted) {
      await work(() => c.setPersonalization(true));
    }
  }

  Widget settings() => ListView(
    padding: const EdgeInsets.all(20),
    children: [
      SectionTitle(t('account'), subtitle: c.user?['display_name'] as String?),
      ListTile(
        leading: const Icon(Icons.link_rounded),
        title: Text(t('shareTitle')),
        onTap: () => Navigator.of(context).push<void>(
          MaterialPageRoute(builder: (_) => SharesView(controller: c)),
        ),
      ),
      ListTile(
        leading: const Icon(Icons.notifications_outlined),
        title: Text(t('dailyReminder')),
        subtitle: Text(
          reminderMinutes == null
              ? t('none')
              : TimeOfDay(
                  hour: reminderMinutes! ~/ 60,
                  minute: reminderMinutes! % 60,
                ).format(context),
        ),
        onTap: busy ? null : configureReminder,
        trailing: reminderMinutes == null
            ? null
            : IconButton(
                tooltip: t('delete'),
                icon: const Icon(Icons.notifications_off_outlined),
                onPressed: busy
                    ? null
                    : () => work(() async {
                        await dailyReminder.clear(c.vault);
                        await readReminder();
                      }),
              ),
      ),
      ListTile(
        leading: const Icon(Icons.track_changes_outlined),
        title: Text(t('habitsTitle')),
        onTap: () => Navigator.of(context).push<void>(
          MaterialPageRoute(builder: (_) => HabitsView(controller: c)),
        ),
      ),
      SwitchListTile(
        secondary: const Icon(Icons.dark_mode_outlined),
        title: Text(t('nightMode')),
        value: c.darkMode,
        onChanged: busy ? null : (value) => work(() => c.setDarkMode(value)),
      ),
      SwitchListTile(
        secondary: const Icon(Icons.lock_outline_rounded),
        title: Text(t('journalLock')),
        subtitle: Text(t('lockDetails')),
        value: c.deviceLock,
        onChanged: busy
            ? null
            : (value) => work(() async {
                try {
                  await c.setDeviceLock(value, t('lockReason'));
                } catch (_) {
                  if (mounted) notify(t('lockUnavailable'));
                }
              }),
      ),
      ListTile(
        leading: const Icon(Icons.self_improvement_rounded),
        title: Text(t('wellbeingTitle')),
        trailing: const Icon(Icons.chevron_right_rounded),
        onTap: busy ? null : openWellbeing,
      ),
      ListTile(
        leading: const Icon(Icons.volunteer_activism_outlined),
        title: Text(t('supportTitle')),
        onTap: () => showSupport(context, c.language),
      ),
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
            SwitchListTile(
              key: const ValueKey('personalization-switch'),
              contentPadding: EdgeInsets.zero,
              title: Text(t('personalTitle')),
              subtitle: Text(t('personalInfo')),
              value: c.personalization,
              onChanged: busy
                  ? null
                  : (value) => work(() => c.setPersonalization(value)),
            ),
            if (c.personalization)
              TextButton(
                onPressed: busy ? null : resetPersonalization,
                child: Text(t('personalReset')),
              ),
            const Divider(),
            Text(t('privacySimple')),
            const SizedBox(height: 16),
            FilledButton.icon(
              onPressed: busy || !c.backup
                  ? null
                  : () => work(c.synchronize, success: 'syncSuccess'),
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
                      await dailyReminder.clear(c.vault);
                      await readReminder();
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
        await dailyReminder.clear(c.vault);
        await readReminder();
        tab = 0;
      });
    }
    field.dispose();
  }
}
