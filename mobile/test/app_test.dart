import 'package:material_ui/material_ui.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:ressenti/api.dart';
import 'package:ressenti/controller.dart';
import 'package:ressenti/main.dart';
import 'package:ressenti/editor.dart';
import 'package:ressenti/entry_detail.dart';
import 'package:ressenti/store.dart';
import 'package:ressenti/wellbeing_view.dart';

import 'store_test.dart' show data, testStore;

Future<void> openNewEntry(
  WidgetTester tester,
  JournalStore store,
  Finder button,
) async {
  await tester.runAsync(() async {
    await tester.tap(button);
    await store.readDraft('alice', JournalStore.newEntryDraftId);
  });
  await tester.pumpAndSettle();
}

class ReviewApi extends JournalApi {
  @override
  Future<Map<String, dynamic>> request(
    String method,
    String path, [
    Map<String, dynamic>? body,
  ]) async {
    expect(path, '/review');
    return {
      'review': {
        'theme_entry_counts': {'sleep': 1},
        'excerpts': [
          {
            'entry_id': 'mine',
            'start': 2,
            'end': 16,
            'quote': 'Je dors mieux.',
          },
        ],
      },
      'trends': {
        'weeks': [
          {'self_rating_count': 1, 'self_rating_mean': 4},
        ],
      },
    };
  }
}

class ReviewController extends JournalController {
  ReviewController(JournalStore store) : super(store, ReviewApi(), store.vault);

  @override
  Future<void> synchronize() async {}
}

void main() {
  late JournalStore store;
  setUp(() async {
    store = await testStore();
    await store.key('alice');
  });
  tearDown(() async {
    await store.db.close();
  });

  testWidgets(
    'The user can correct an estimate without changing the AI result',
    (tester) async {
      final controller = JournalController(store, JournalApi(), store.vault)
        ..user = {'id': 'alice'};
      final id = (await tester.runAsync(() async {
        await store.save('alice', data('Texte analysé.'));
        final entry = (await store.entries('alice')).single;
        final id = entry['id'] as String;
        await store.setAnalysis('alice', id, {
          'status': 'estimated',
          'emotions': ['joy'],
        });
        await controller.reload();
        return id;
      }))!;
      await tester.pumpWidget(
        MaterialApp(
          home: EntryDetail(
            controller: controller,
            entryId: id,
            run: (action, {success}) async {
              await action();
              return true;
            },
            onEdit: (_) async {},
            onPreferences: () {},
          ),
        ),
      );
      final correct = find.byKey(const ValueKey('correct-analysis'));
      await tester.scrollUntilVisible(
        correct,
        180,
        scrollable: find.byType(Scrollable).first,
      );
      await tester.pumpAndSettle();
      await tester.runAsync(() => tester.tap(correct));
      await tester.pumpAndSettle();
      await tester.tap(find.byKey(const ValueKey('feedback-fear')));
      const note = 'De l’appréhension';
      await tester.enterText(
        find.byKey(const ValueKey('feedback-custom-note')),
        note,
      );
      await tester.pumpAndSettle();
      await tester.runAsync(() async {
        await tester.tap(find.text('Enregistrer mon retour'));
        for (var i = 0; i < 50; i++) {
          if (controller.entries.single['analysis_feedback'] != null) break;
          await Future<void>.delayed(const Duration(milliseconds: 10));
        }
        expect(controller.entries.single['analysis_feedback'], isNotNull);
      });
      await tester.pumpAndSettle();
      expect(controller.entries.single['analysis_feedback']['emotions'], [
        'fear',
      ]);
      expect(controller.entries.single['analysis']['emotions'], ['joy']);
      expect(find.text(note), findsOneWidget);
      expect(tester.takeException(), isNull);
    },
  );
  testWidgets('Login renders in three languages with Arabic RTL', (
    tester,
  ) async {
    final c = JournalController(store, JournalApi(), store.vault);
    await tester.pumpWidget(RessentiApp(controller: c));
    await tester.pumpAndSettle();
    expect(find.text('Se connecter'), findsOneWidget);
    await c.setLanguage('en');
    await tester.pumpAndSettle();
    expect(find.text('Sign in'), findsOneWidget);
    await c.setLanguage('ar');
    await tester.pumpAndSettle();
    expect(find.text('تسجيل الدخول'), findsOneWidget);
    expect(
      Directionality.of(tester.element(find.text('تسجيل الدخول'))),
      TextDirection.rtl,
    );
    expect(tester.takeException(), isNull);
  });
  testWidgets('Entry editor saves real form data locally without networking', (
    tester,
  ) async {
    final c = JournalController(store, JournalApi(), store.vault)
      ..user = {'id': 'alice'};
    await tester.pumpWidget(MaterialApp(home: EntryEditor(controller: c)));
    await tester.enterText(
      find.byKey(const ValueKey('entry-text')),
      'A meaningful journal entry.',
    );
    final mood = find.byKey(const ValueKey('mood-4'));
    await tester.ensureVisible(mood);
    await tester.tap(mood);
    await tester.pumpAndSettle();
    await tester.runAsync(() async {
      await tester.tap(find.text('Enregistrer sur cet appareil'));
      for (var n = 0; n < 100; n++) {
        if ((await store.entries('alice')).isNotEmpty) break;
        await Future<void>.delayed(const Duration(milliseconds: 20));
      }
    });
    await tester.pumpAndSettle();
    final data = (await tester.runAsync(() => store.entries('alice')))!
        .single['data'];
    expect(data['text'], 'A meaningful journal entry.');
    expect(data['self_rating'], 4);
    expect(tester.takeException(), isNull);
  });

  test(
    'Quote highlighting verifies Unicode offsets against the current text',
    () {
      const text = '🌿 Je dors mieux.';
      final matched = sourceText(text, {
        'start': 2,
        'end': 16,
        'quote': 'Je dors mieux.',
      });
      expect(matched.toPlainText(), text);
      expect(matched.children?[1].toPlainText(), 'Je dors mieux.');
      final outdated = sourceText(text, {
        'start': 2,
        'end': 16,
        'quote': 'Je dors moins.',
      });
      expect(outdated.children, isNull);
      expect(outdated.toPlainText(), text);
    },
  );

  testWidgets('A review source opens its journal entry on a narrow screen', (
    tester,
  ) async {
    tester.view.devicePixelRatio = 1;
    tester.view.physicalSize = const Size(390, 844);
    addTearDown(tester.view.resetDevicePixelRatio);
    addTearDown(tester.view.resetPhysicalSize);
    final controller = ReviewController(store)
      ..user = {'id': 'alice', 'sync_enabled': true, 'analysis_enabled': true}
      ..entries = [
        {
          'id': 'mine',
          'data': {
            'title': 'Une nuit plus calme',
            'text': '🌿 Je dors mieux.',
            'language': 'fr',
            'journal_date': '2026-11-20',
            'self_rating': 4,
          },
        },
      ];
    await tester.pumpWidget(RessentiApp(controller: controller));
    await tester.tap(find.text('Bilan'));
    await tester.pumpAndSettle();
    await tester.tap(find.text('Préparer le bilan'));
    await tester.pumpAndSettle();
    final source = find.byKey(const ValueKey('source-mine'));
    await tester.ensureVisible(source);
    await tester.tap(source);
    await tester.pumpAndSettle();
    expect(find.byType(EntryDetail), findsOneWidget);
    expect(find.text('Une nuit plus calme'), findsOneWidget);
    expect(tester.takeException(), isNull);
  });

  testWidgets(
    'A mood shortcut prefills a new entry and earlier weeks keep their own ratings',
    (tester) async {
      tester.view.devicePixelRatio = 1;
      tester.view.physicalSize = const Size(390, 844);
      addTearDown(tester.view.resetDevicePixelRatio);
      addTearDown(tester.view.resetPhysicalSize);
      final now = DateTime.now();
      final past = DateTime(now.year, now.month, now.day - 10);
      final controller = ReviewController(store)
        ..user = {'id': 'alice'}
        ..entries = [
          {
            'id': 'older',
            'data': {
              'title': 'Une autre semaine',
              'text': 'Je suis sorti me promener.',
              'language': 'fr',
              'journal_date': past.toIso8601String().substring(0, 10),
              'self_rating': 2,
            },
          },
        ];
      await tester.pumpWidget(RessentiApp(controller: controller));
      await tester.pumpAndSettle();
      await openNewEntry(
        tester,
        store,
        find.byKey(const ValueKey('quick-mood-4')),
      );
      expect(
        tester.widget<EntryEditor>(find.byType(EntryEditor)).initialMood,
        4,
      );
      Navigator.of(tester.element(find.byType(EntryEditor))).pop();
      await tester.pumpAndSettle();
      await tester.tap(find.text('Tendances'));
      await tester.pumpAndSettle();
      expect(find.text('—'), findsOneWidget);
      await tester.tap(find.byKey(const ValueKey('previous-week')));
      await tester.pumpAndSettle();
      expect(find.text('2.0 / 5'), findsOneWidget);
      expect(tester.takeException(), isNull);
    },
  );

  testWidgets(
    'Journal opens exercises and the weekly trend on a narrow Arabic screen',
    (tester) async {
      tester.view.devicePixelRatio = 1;
      tester.view.physicalSize = const Size(320, 720);
      addTearDown(tester.view.resetDevicePixelRatio);
      addTearDown(tester.view.resetPhysicalSize);
      final controller = ReviewController(store)
        ..language = 'ar'
        ..darkMode = true
        ..user = {'id': 'alice'}
        ..entries = [
          {
            'id': 'today',
            'data': {
              ...data('كتبت عن يومي.'),
              'journal_date': DateTime.now().toIso8601String().substring(0, 10),
            },
          },
        ];
      await tester.pumpWidget(RessentiApp(controller: controller));
      await tester.pumpAndSettle();
      final pause = find.byKey(const ValueKey('journal-pause'));
      expect(Directionality.of(tester.element(pause)), TextDirection.rtl);
      await tester.tap(pause);
      await tester.pumpAndSettle();
      expect(find.byType(WellbeingView), findsOneWidget);
      Navigator.of(tester.element(find.byType(WellbeingView))).pop();
      await tester.pumpAndSettle();
      final week = find.byKey(const ValueKey('journal-week'));
      await tester.ensureVisible(week);
      await tester.tap(week);
      await tester.pumpAndSettle();
      expect(find.byKey(const ValueKey('previous-week')), findsOneWidget);
      expect(tester.takeException(), isNull);
    },
  );

  testWidgets(
    'A draft stays encrypted and restores before it becomes an entry',
    (tester) async {
      final controller = JournalController(store, JournalApi(), store.vault)
        ..user = {'id': 'alice'};
      const text = 'Du texte privé à reprendre plus tard.';
      const latest = '$text Une dernière phrase.';
      Future<Map<String, dynamic>?> storedDraft(String expected) async {
        Map<String, dynamic>? draft;
        for (var i = 0; i < 50; i++) {
          draft = await store.readDraft('alice', JournalStore.newEntryDraftId);
          if (draft?['text'] == expected) break;
          await Future<void>.delayed(const Duration(milliseconds: 10));
        }
        return draft;
      }

      await tester.pumpWidget(RessentiApp(controller: controller));
      await tester.pumpAndSettle();
      final write = find.byKey(const ValueKey('write-entry'));
      await openNewEntry(
        tester,
        store,
        find.byKey(const ValueKey('quick-mood-2')),
      );
      final body = find.byKey(const ValueKey('entry-text'));
      await tester.enterText(body, text);
      await tester.pump();
      final input = find.descendant(
        of: body,
        matching: find.byType(EditableText),
      );
      expect(tester.widget<EditableText>(input).focusNode.hasFocus, isTrue);
      await tester.runAsync(() async {
        tester.binding.handleAppLifecycleStateChanged(
          AppLifecycleState.inactive,
        );
        expect((await storedDraft(text))?['text'], text);
      });
      tester.binding.handleAppLifecycleStateChanged(AppLifecycleState.resumed);
      await tester.ensureVisible(body);
      await tester.pump();
      await tester.enterText(body, latest);
      await tester.pump();

      await tester.runAsync(() async {
        await Navigator.of(tester.element(find.byType(EntryEditor))).maybePop();
        final draft = await storedDraft(latest);
        expect(draft?['text'], latest);
        expect(draft?['self_rating'], 2);
        expect(
          await store.readDraft('bob', JournalStore.newEntryDraftId),
          isNull,
        );
        expect(await store.changes('alice'), isEmpty);
        expect(
          (await store.db.query('drafts')).single['payload'],
          isNot(contains(text)),
        );
      });
      await tester.pumpAndSettle();
      expect(find.byType(EntryEditor), findsNothing);

      await openNewEntry(tester, store, write);
      expect(tester.widget<TextFormField>(body).controller?.text, latest);
      expect(find.text('Votre brouillon a été retrouvé.'), findsOneWidget);
      await tester.runAsync(() async {
        await tester.tap(find.text('Enregistrer sur cet appareil'));
        for (var i = 0; i < 50; i++) {
          if ((await store.entries('alice')).isNotEmpty) break;
          await Future<void>.delayed(const Duration(milliseconds: 10));
        }
        expect(
          await store.readDraft('alice', JournalStore.newEntryDraftId),
          isNull,
        );
        expect((await store.entries('alice')).single['data']['self_rating'], 2);
        expect(await store.changes('alice'), hasLength(1));
      });
      await tester.pumpAndSettle();
      expect(tester.takeException(), isNull);
    },
  );
}
