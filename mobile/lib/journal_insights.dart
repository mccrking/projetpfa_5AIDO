import 'words.dart';

const _topics = <String, List<String>>{
  'studies': [
    'examen',
    'examens',
    'révision',
    'exam',
    'exams',
    'studying',
    'امتحان',
    'دراسة',
    'الامتحان',
  ],
  'work': [
    'travail',
    'bureau',
    'collègue',
    'work',
    'office',
    'coworker',
    'العمل',
    'خدمة',
  ],
  'family': ['famille', 'parents', 'family', 'enfants', 'العائلة', 'الوالدين'],
  'sleep': [
    'sommeil',
    'dormi',
    'insomnie',
    'sleep',
    'slept',
    'insomnia',
    'النوم',
    'نعست',
  ],
  'leisure': ['sport', 'loisirs', 'hobby', 'رياضة', 'هواية'],
};

Set<String> _tokens(String text) => RegExp(
  r'[\p{L}\p{M}]+',
  unicode: true,
).allMatches(text.toLowerCase()).map((match) => match.group(0)!).toSet();

Map<String, int> recurringWords(Iterable<String> texts) {
  const common = {
    'avec',
    'alors',
    'aussi',
    'avoir',
    'cela',
    'cette',
    'comme',
    'dans',
    'depuis',
    'donc',
    'elles',
    'encore',
    'entre',
    'étais',
    'était',
    'être',
    'faire',
    'mais',
    'même',
    'moins',
    'nous',
    'notre',
    'leurs',
    'plus',
    'pour',
    'quand',
    'sans',
    'sont',
    'tout',
    'tous',
    'toute',
    'très',
    'vous',
    'your',
    'also',
    'after',
    'about',
    'because',
    'before',
    'could',
    'from',
    'have',
    'into',
    'just',
    'like',
    'more',
    'only',
    'over',
    'some',
    'than',
    'that',
    'them',
    'then',
    'there',
    'they',
    'this',
    'what',
    'when',
    'where',
    'will',
    'with',
    'would',
    'كان',
    'كنت',
    'كانت',
    'هذا',
    'هذه',
    'الذي',
    'التي',
    'عندي',
    'أنا',
    'إلى',
    'علي',
    'على',
    'علاش',
    'باش',
  };
  final occurrences = <String, int>{};
  for (final text in texts) {
    for (final word in _tokens(text)) {
      if (word.length >= 4 && word.length <= 24 && !common.contains(word)) {
        occurrences.update(word, (count) => count + 1, ifAbsent: () => 1);
      }
    }
  }
  final ranked = occurrences.entries.where((entry) => entry.value >= 2).toList()
    ..sort((a, b) {
      final count = b.value.compareTo(a.value);
      return count == 0 ? a.key.compareTo(b.key) : count;
    });
  return Map.fromEntries(ranked.take(12));
}

List<String> suggestTags(String text, String language, List<String> current) {
  final tokens = _tokens(text);
  final existing = current.map((tag) => tag.toLowerCase()).toSet();
  return [
    for (final topic in _topics.entries)
      if (topic.value.any(tokens.contains) &&
          !existing.contains(tr(language, topic.key).toLowerCase()))
        tr(language, topic.key),
  ].take((10 - current.length).clamp(0, 10)).toList();
}

// A small set of explicit statements triggers an invitation to seek support.
// This rule is used locally. It does not estimate a user's level of risk.
bool showsSupportPrompt(String text) {
  final normalized = text
      .toLowerCase()
      .replaceAll(RegExp(r'[^\p{L}\p{M}]+', unicode: true), ' ')
      .trim();
  const phrases = [
    'je vais me suicider',
    'je veux me suicider',
    'je veux me tuer',
    'je vais me faire du mal',
    'i want to kill myself',
    'i am going to kill myself',
    'i want to end my life',
    'i want to hurt myself',
    'أريد أن أقتل نفسي',
    'أريد الانتحار',
    'سأقتل نفسي',
    'بغيت نقتل راسي',
  ];
  return phrases.any((phrase) => ' $normalized '.contains(' $phrase '));
}
