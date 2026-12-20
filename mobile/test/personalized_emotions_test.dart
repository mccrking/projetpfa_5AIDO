import 'package:flutter_test/flutter_test.dart';
import 'package:ressenti/api.dart';
import 'package:ressenti/controller.dart';

import 'store_test.dart' show data, testStore;

void main() {
  test(
    'Personal suggestions require consistent local opt-in feedback',
    () async {
      final store = await testStore();
      addTearDown(store.db.close);
      final controller = JournalController(store, JournalApi(), store.vault)
        ..user = {'id': 'alice'};
      addTearDown(controller.dispose);
      await store.key('alice');

      Future<Map<String, dynamic>> analyzedEntry(String text) async {
        await store.save('alice', data(text));
        final entry = (await store.entries('alice'))
            .singleWhere((entry) => entry['data']['text'] == text);
        await store.setAnalysis('alice', entry['id'], {
          'emotions': ['sadness'],
          'themes': [
            {'theme': 'work'},
          ],
        });
        await controller.reload();
        return controller.entries.singleWhere(
          (row) => row['id'] == entry['id'],
        );
      }

      const correction = {
        'kind': 'correction',
        'emotions': ['fatigue'],
      };
      final old = await analyzedEntry('Before switching on personalization');
      await controller.recordAnalysisFeedback(old['id'], correction);
      final target = await analyzedEntry('Today after work');
      expect(controller.personalFeeling(target), isNull);

      await controller.setPersonalization(true);
      for (final text in ['Late shift at work', 'Long meeting today']) {
        final entry = await analyzedEntry(text);
        await controller.recordAnalysisFeedback(entry['id'], correction);
      }
      expect(controller.personalFeeling(target), isNull);

      final third = await analyzedEntry('Another full day at work');
      final outbox = await store.changes('alice');
      await controller.recordAnalysisFeedback(third['id'], correction);
      expect(controller.personalFeeling(target), (
        feeling: 'fatigue',
        examples: 3,
      ));
      expect(await store.changes('alice'), outbox);

      final conflicting = await analyzedEntry('A different day at work');
      await controller.recordAnalysisFeedback(conflicting['id'], {
        'kind': 'agreement',
      });
      expect(controller.personalFeeling(target), isNull);
      await controller.recordAnalysisFeedback(conflicting['id'], null);
      expect(controller.personalFeeling(target)?.feeling, 'fatigue');

      await controller.persist();
      final restored = JournalController(store, JournalApi(), store.vault);
      addTearDown(restored.dispose);
      await restored.restore();
      expect(restored.personalFeeling(target)?.feeling, 'fatigue');
      await restored.setPersonalization(true);
      expect(restored.personalFeeling(target), isNull);
      final saved = restored.entries.singleWhere(
        (entry) => entry['id'] == third['id'],
      );
      expect(saved['analysis_feedback']['emotions'], ['fatigue']);
      await restored.setPersonalization(false);
      expect(restored.personalization, isFalse);
    },
  );
}
