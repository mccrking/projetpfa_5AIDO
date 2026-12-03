import 'dart:math' as math;

import 'package:material_ui/material_ui.dart';

import 'design.dart';
import 'journal_insights.dart';
import 'words.dart';

double? meanValues(Iterable<num> values) =>
    values.isEmpty ? null : values.reduce((a, b) => a + b) / values.length;

double? sleepMoodCorrelation(List<(double, double)> pairs) {
  if (pairs.length < 7) return null;
  final sleepMean = meanValues(pairs.map((pair) => pair.$1))!;
  final moodMean = meanValues(pairs.map((pair) => pair.$2))!;
  var covariance = 0.0, sleepVariance = 0.0, moodVariance = 0.0;
  for (final (sleep, mood) in pairs) {
    final x = sleep - sleepMean;
    final y = mood - moodMean;
    covariance += x * y;
    sleepVariance += x * x;
    moodVariance += y * y;
  }
  final spread = math.sqrt(sleepVariance * moodVariance);
  return spread == 0 ? null : (covariance / spread).clamp(-1, 1).toDouble();
}

class TrendInsights extends StatelessWidget {
  final String language;
  final DateTime today;
  final List<String> days;
  final Map<String, List<Map<String, dynamic>>> byDate;
  final ValueChanged<String> onDay;
  const TrendInsights({
    super.key,
    required this.language,
    required this.today,
    required this.days,
    required this.byDate,
    required this.onDay,
  });

  String t(String key) => tr(language, key);

  Iterable<Map> dataOn(String day) =>
      (byDate[day] ?? const []).map((e) => e['data'] as Map);
  double? value(String day, String field) =>
      meanValues(dataOn(day).map((data) => data[field]).whereType<num>());

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    final todayKey = dateKey(today);
    final recent = List.generate(
      7,
      (i) => dateKey(DateTime(today.year, today.month, today.day - 6 + i)),
    );
    final previousEnd = DateTime.parse(days.first);
    final prior = List.generate(
      7,
      (i) => dateKey(
        DateTime(previousEnd.year, previousEnd.month, previousEnd.day - 7 + i),
      ),
    );
    final weekly = recent.expand(dataOn).toList();
    final words = recurringWords(
      weekly.map((entry) => entry['text']).whereType<String>(),
    );
    final sleepMoodPairs = <(double, double)>[];
    final sleepEnergyPairs = <(double, double)>[];
    for (var offset = 0; offset < 30; offset++) {
      final day = dateKey(
        DateTime(today.year, today.month, today.day - offset),
      );
      final sleep = value(day, 'sleep_hours');
      final mood = value(day, 'self_rating');
      final energy = value(day, 'energy');
      if (sleep != null && mood != null) sleepMoodPairs.add((sleep, mood));
      if (sleep != null && energy != null) {
        sleepEnergyPairs.add((sleep, energy));
      }
    }
    final correlation = sleepMoodCorrelation(sleepMoodPairs);
    final energyCorrelation = sleepMoodCorrelation(sleepEnergyPairs);
    final tags = <String, int>{};
    for (final item in weekly) {
      for (final tag
          in (item['tags'] as List? ?? const []).whereType<String>().toSet()) {
        tags.update(tag, (count) => count + 1, ifAbsent: () => 1);
      }
    }
    final rankedTags = tags.keys.toList()
      ..sort((a, b) {
        final comparison = tags[b]!.compareTo(tags[a]!);
        return comparison == 0 ? a.compareTo(b) : comparison;
      });
    final ratedDays =
        recent.where((day) => value(day, 'self_rating') != null).toList()..sort(
          (a, b) =>
              value(a, 'self_rating')!.compareTo(value(b, 'self_rating')!),
        );
    String sentence(String key, Map<String, Object> values) {
      var message = t(key);
      for (final entry in values.entries) {
        message = message.replaceFirst('{${entry.key}}', '${entry.value}');
      }
      return message;
    }

    final weeklySummary = [
      sentence('weekSummaryText', {'count': weekly.length}),
      if (ratedDays.isNotEmpty)
        sentence('weekSummaryMood', {
          'low': value(ratedDays.first, 'self_rating')!.toStringAsFixed(1),
          'lowDay': shortDate(context, ratedDays.first),
          'high': value(ratedDays.last, 'self_rating')!.toStringAsFixed(1),
          'highDay': shortDate(context, ratedDays.last),
        }),
      if (rankedTags.isNotEmpty)
        sentence('weekSummaryTags', {'tags': rankedTags.take(4).join(', ')}),
    ].join(' ');
    var streak = 0;
    final offset = byDate.containsKey(todayKey) ? 0 : 1;
    while (byDate.containsKey(
      dateKey(DateTime(today.year, today.month, today.day - offset - streak)),
    )) {
      streak++;
    }

    final colors = [
      theme.colorScheme.primary,
      theme.colorScheme.error,
      theme.colorScheme.tertiary,
    ];
    final series = [
      [
        for (final day in days)
          if (value(day, 'self_rating') case final rating?)
            rating * 2
          else
            null,
      ],
      [for (final day in days) value(day, 'stress')],
      [for (final day in days) value(day, 'energy')],
    ];
    final labels = [t('mood'), t('stress'), t('energy')];
    String averageFor(List<String> period) =>
        meanValues(
          period
              .expand(dataOn)
              .map((data) => data['self_rating'])
              .whereType<num>(),
        )?.toStringAsFixed(1) ??
        '—';

    return Column(
      children: [
        Surface(
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              SectionTitle(t('stressEnergyChart'), subtitle: t('chartAxis')),
              SizedBox(
                height: 118,
                width: double.infinity,
                child: CustomPaint(
                  painter: _TrendLines(
                    series,
                    colors,
                    theme.colorScheme.outlineVariant,
                    Directionality.of(context),
                  ),
                ),
              ),
              const SizedBox(height: 8),
              for (var i = 0; i < labels.length; i++)
                Row(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Icon(Icons.circle, size: 12, color: colors[i]),
                    const SizedBox(width: 8),
                    Expanded(
                      child: Text(
                        '${labels[i]} · ${series[i].map((n) => n?.toStringAsFixed(1) ?? '—').join(' · ')}',
                        style: theme.textTheme.bodySmall,
                      ),
                    ),
                  ],
                ),
              const Divider(),
              Text(t('weeklyComparison'), style: theme.textTheme.titleLarge),
              Text('${t('selectedPeriod')} · ${averageFor(days)} / 5'),
              Text('${t('earlierPeriod')} · ${averageFor(prior)} / 5'),
            ],
          ),
        ),
        const SizedBox(height: 14),
        Surface(
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              SectionTitle(t('weeklySummary')),
              Text(weeklySummary),
              const SizedBox(height: 8),
              Text('${t('currentStreak')} · $streak'),
              const Divider(),
              Text(t('sleepAndMood'), style: theme.textTheme.titleLarge),
              if (correlation != null) ...[
                Text(
                  t(
                    correlation >= .3
                        ? 'sleepPositive'
                        : correlation <= -.3
                        ? 'sleepNegative'
                        : 'sleepUnclear',
                  ),
                ),
                Text(
                  '${t('pairedDays')} · ${sleepMoodPairs.length}    r = ${correlation.toStringAsFixed(2)}',
                ),
              ],
              Text(
                t(correlation == null ? 'sleepPairMissing' : 'sleepPairHint'),
              ),
              const Divider(),
              Text(t('sleepAndEnergy'), style: theme.textTheme.titleLarge),
              if (energyCorrelation == null)
                Text(t('sleepEnergyMissing'))
              else ...[
                Text(
                  t(
                    energyCorrelation >= .3
                        ? 'sleepEnergyPositive'
                        : energyCorrelation <= -.3
                        ? 'sleepEnergyNegative'
                        : 'sleepUnclear',
                  ),
                ),
                Text(
                  '${t('pairedDays')} · ${sleepEnergyPairs.length}    r = ${energyCorrelation.toStringAsFixed(2)}',
                ),
                Text(t('sleepPairHint')),
              ],
              if (words.isNotEmpty) ...[
                const Divider(),
                Text(t('wordCloud'), style: theme.textTheme.titleLarge),
                Wrap(
                  spacing: 12,
                  runSpacing: 6,
                  children: [
                    for (final word in words.entries)
                      Text(
                        word.key,
                        style: TextStyle(
                          color: theme.colorScheme.primary,
                          fontSize: (14 + math.min(word.value, 7) * 2)
                              .toDouble(),
                          fontWeight: FontWeight.w600,
                        ),
                      ),
                  ],
                ),
              ],
              if (byDate.isNotEmpty) ...[
                const Divider(),
                Text(t('journalMilestones'), style: theme.textTheme.titleLarge),
                Wrap(
                  spacing: 8,
                  children: [
                    Chip(
                      avatar: const Icon(Icons.spa_outlined, size: 17),
                      label: Text(t('firstJournalDay')),
                    ),
                    if (byDate.length >= 7)
                      Chip(
                        avatar: const Icon(
                          Icons.event_available_outlined,
                          size: 17,
                        ),
                        label: Text(t('sevenJournalDays')),
                      ),
                  ],
                ),
              ],
            ],
          ),
        ),
        const SizedBox(height: 14),
        Surface(
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              SectionTitle(t('calendarMood'), subtitle: t('calendarLegend')),
              SizedBox(
                height: 140,
                child: ListView.builder(
                  scrollDirection: Axis.horizontal,
                  reverse: true,
                  itemCount: 53,
                  itemExtent: 20,
                  itemBuilder: (context, week) => Column(
                    children: [
                      for (var day = 6; day >= 0; day--)
                        _calendarCell(
                          context,
                          DateTime(
                            today.year,
                            today.month,
                            today.day - week * 7 - day,
                          ),
                        ),
                    ],
                  ),
                ),
              ),
            ],
          ),
        ),
      ],
    );
  }

  Widget _calendarCell(BuildContext context, DateTime date) {
    final day = dateKey(date);
    final rating = value(day, 'self_rating');
    final label =
        '${shortDate(context, day)} · ${rating?.toStringAsFixed(1) ?? t('none')}';
    return Tooltip(
      message: label,
      child: InkWell(
        onTap: byDate.containsKey(day) ? () => onDay(day) : null,
        child: Container(
          width: 16,
          height: 16,
          margin: const EdgeInsets.all(2),
          decoration: BoxDecoration(
            color: rating == null
                ? Theme.of(context).colorScheme.surfaceContainerHighest
                : moodAccents[rating.round() - 1],
            borderRadius: BorderRadius.circular(3),
          ),
        ),
      ),
    );
  }
}

class _TrendLines extends CustomPainter {
  final List<List<double?>> series;
  final List<Color> colors;
  final Color grid;
  final TextDirection direction;
  const _TrendLines(this.series, this.colors, this.grid, this.direction);

  @override
  void paint(Canvas canvas, Size size) {
    const margin = 4.0;
    for (var i = 0; i < 3; i++) {
      final y = margin + (size.height - margin * 2) * i / 2;
      canvas.drawLine(
        Offset(0, y),
        Offset(size.width, y),
        Paint()..color = grid,
      );
    }
    for (var index = 0; index < series.length; index++) {
      final paint = Paint()
        ..color = colors[index]
        ..strokeWidth = 2;
      Offset? previous;
      for (final (position, value) in series[index].indexed) {
        if (value == null) {
          previous = null;
          continue;
        }
        final fraction = position / 6;
        final x =
            margin +
            (size.width - margin * 2) *
                (direction == TextDirection.rtl ? 1 - fraction : fraction);
        final y = margin + (size.height - margin * 2) * (1 - value / 10);
        final point = Offset(x, y);
        if (previous != null) canvas.drawLine(previous, point, paint);
        canvas.drawCircle(point, 3, paint);
        previous = point;
      }
    }
  }

  @override
  bool shouldRepaint(covariant _TrendLines oldDelegate) =>
      oldDelegate.series != series ||
      oldDelegate.colors != colors ||
      oldDelegate.grid != grid ||
      oldDelegate.direction != direction;
}
