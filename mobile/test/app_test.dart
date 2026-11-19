import 'package:material_ui/material_ui.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:ressenti/api.dart';
import 'package:ressenti/controller.dart';
import 'package:ressenti/main.dart';
import 'package:ressenti/editor.dart';
import 'package:ressenti/store.dart';

import 'store_test.dart' show testStore;

void main() {
  late JournalStore store;
  setUp(() async {
    store = await testStore();
    await store.key('alice');
  });
  tearDown(() async {
    await store.db.close();
  });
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
    final fields = find.byType(TextFormField);
    await tester.enterText(fields.at(0), 'My title');
    await tester.enterText(fields.at(1), 'A meaningful journal entry.');
    await tester.scrollUntilVisible(
      find.text('Enregistrer sur cet appareil'),
      400,
      scrollable: find
          .descendant(
            of: find.byType(ListView),
            matching: find.byType(Scrollable),
          )
          .first,
    );
    await tester.runAsync(() async {
      await tester.tap(find.text('Enregistrer sur cet appareil'));
      for (var n = 0; n < 100; n++) {
        if ((await store.entries('alice')).isNotEmpty) break;
        await Future<void>.delayed(const Duration(milliseconds: 20));
      }
    });
    await tester.pumpAndSettle();
    expect(
      (await tester.runAsync(() => store.entries('alice')))!
          .single['data']['text'],
      'A meaningful journal entry.',
    );
    expect(tester.takeException(), isNull);
  });
}
