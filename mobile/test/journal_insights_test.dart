import 'package:flutter_test/flutter_test.dart';
import 'package:material_ui/material_ui.dart';
import 'package:ressenti/journal_insights.dart';
import 'package:ressenti/journal_lock.dart';
import 'package:ressenti/trend_insights.dart';

void main() {
  testWidgets(
    'the lock hides the journal until authentication and after backgrounding',
    (tester) async {
      var accepted = false;
      await tester.pumpWidget(
        MaterialApp(
          home: JournalLock(
            enabled: true,
            language: 'fr',
            authenticate: () async => accepted,
            child: const Scaffold(body: Text('Private journal')),
          ),
        ),
      );
      expect(find.text('Journal verrouillé'), findsOneWidget);
      expect(find.text('Private journal').hitTestable(), findsNothing);
      await tester.tap(find.text('Déverrouiller'));
      await tester.pumpAndSettle();
      expect(find.text('Journal verrouillé'), findsOneWidget);
      accepted = true;
      await tester.tap(find.text('Déverrouiller'));
      await tester.pumpAndSettle();
      expect(find.text('Journal verrouillé'), findsNothing);
      expect(find.text('Private journal').hitTestable(), findsOneWidget);
      tester.binding.handleAppLifecycleStateChanged(AppLifecycleState.paused);
      tester.binding.handleAppLifecycleStateChanged(AppLifecycleState.resumed);
      await tester.pumpAndSettle();
      expect(find.text('Journal verrouillé'), findsOneWidget);
      expect(find.text('Private journal').hitTestable(), findsNothing);
    },
  );

  test('suggested tags match whole words and exclude existing tags', () {
    expect(suggestTags('Examens et famille', 'fr', ['Famille']), ['Études']);
    expect(suggestTags('homework', 'en', []), isEmpty);
    expect(suggestTags('كان عندي امتحان', 'ar', []), ['الدراسة']);
  });

  test('the support prompt responds to explicit distress in all supported languages', () {
    expect(showsSupportPrompt('Je veux me faire du bien.'), isFalse);
    expect(showsSupportPrompt('Je vais me faire du mal.'), isTrue);
    expect(showsSupportPrompt('I want to hurt myself.'), isTrue);
    expect(showsSupportPrompt('أريد الانتحار.'), isTrue);
  });

  test('sleep and mood association requires enough varied pairs', () {
    expect(sleepMoodCorrelation([(7, 5), (8, 3)]), isNull);
    expect(sleepMoodCorrelation(List.filled(7, (8.0, 5.0))), isNull);
    expect(
      sleepMoodCorrelation(
        List.generate(7, (i) => (i.toDouble(), (7 - i).toDouble())),
      ),
      closeTo(-1, 0.00001),
    );
  });
}
