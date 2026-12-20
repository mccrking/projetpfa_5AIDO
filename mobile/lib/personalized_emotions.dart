const feedbackFeelings = [
  'joy',
  'sadness',
  'anger',
  'fear',
  'surprise',
  'disgust',
  'fatigue',
];

Set<String> _themes(Map analysis) => {
  for (final item in (analysis['themes'] as List? ?? const []).whereType<Map>())
    if (item['theme'] case final String theme) theme,
};

/// A suggestion requires three coherent, distinct entries for a shared topic.
/// Free-text comments and unused model scores never influence the suggestion.
({String feeling, int examples})? suggestPersonalFeeling(
  Map entry,
  Iterable<Map<String, dynamic>> history,
  String generation,
) {
  final data = entry['data'];
  final analysis = entry['analysis'];
  if (data is! Map || analysis is! Map || entry['analysis_feedback'] != null) {
    return null;
  }
  final evidenceByTheme = {
    for (final theme in _themes(analysis)) theme: <String, Set<String>>{},
  };
  if (evidenceByTheme.isEmpty) return null;

  final currentText = _normalize(data['text']);
  for (final previous in history) {
    if (previous['id'] == entry['id'] || previous['deleted'] == 1) continue;
    final previousData = previous['data'];
    final estimate = previous['analysis'];
    final feedback = previous['analysis_feedback'];
    if (previousData is! Map ||
        previousData['language'] != data['language'] ||
        estimate is! Map ||
        feedback is! Map ||
        feedback['personalization_generation'] != generation) {
      continue;
    }
    final feelings = switch (feedback['kind']) {
      'agreement' => estimate['emotions'],
      'correction' => feedback['emotions'],
      _ => null,
    };
    if (feelings is! List || feelings.length != 1) continue;
    final feeling = feelings.single;
    if (feeling is! String || !feedbackFeelings.contains(feeling)) continue;
    final text = _normalize(previousData['text']);
    if (text.isEmpty || text == currentText) continue;
    for (final theme in _themes(estimate)) {
      evidenceByTheme[theme]?.putIfAbsent(text, () => {}).add(feeling);
    }
  }

  final suggestions = <String, int>{};
  for (final examples in evidenceByTheme.values) {
    if (examples.length < 3) continue;
    final feelings = examples.values.expand((vote) => vote).toSet();
    if (feelings.length != 1) continue;
    final feeling = feelings.single;
    if (examples.length > (suggestions[feeling] ?? 0)) {
      suggestions[feeling] = examples.length;
    }
  }
  if (suggestions.length != 1) return null;
  final selected = suggestions.entries.single;
  return (feeling: selected.key, examples: selected.value);
}

String _normalize(Object? value) => value is String
    ? value.trim().toLowerCase().replaceAll(RegExp(r'\s+'), ' ')
    : '';
