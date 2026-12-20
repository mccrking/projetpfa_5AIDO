import 'package:flutter/services.dart';
import 'package:material_ui/material_ui.dart';
import 'package:pdf/widgets.dart' as pdf;
import 'package:printing/printing.dart';

import 'controller.dart';
import 'design.dart';
import 'journal_view.dart';
import 'monthly_report.dart';
import 'trend_insights.dart';
import 'words.dart';

class TrendsView extends StatefulWidget {
  final JournalController controller;
  final ValueChanged<Map<String, dynamic>> onOpen;

  const TrendsView({super.key, required this.controller, required this.onOpen});

  @override
  State<TrendsView> createState() => _TrendsViewState();
}

class _TrendsViewState extends State<TrendsView> {
  String? selectedDay;
  int previousWeeks = 0;
  bool exporting = false;

  void changeWeek(int week) => setState(() {
    previousWeeks = week;
    selectedDay = null;
  });

  Future<void> exportMonth(
    BuildContext button,
    DateTime month,
    Map<String, List<Map<String, dynamic>>> entries,
  ) async {
    final language = widget.controller.language;
    String t(String key) => tr(language, key);
    final label = MaterialLocalizations.of(context).formatMonthYear(month);
    final renderBox = button.findRenderObject();
    final bounds = renderBox is RenderBox
        ? renderBox.localToGlobal(Offset.zero) & renderBox.size
        : null;
    setState(() => exporting = true);
    try {
      final confirmed = await showDialog<bool>(
        context: context,
        builder: (context) => AlertDialog(
          title: Text('${t('monthlyReport')} · $label'),
          content: Text(t('reportScope')),
          actions: [
            TextButton(
              onPressed: () => Navigator.pop(context),
              child: Text(t('cancel')),
            ),
            FilledButton(
              onPressed: () => Navigator.pop(context, true),
              child: Text(t('shareReport')),
            ),
          ],
        ),
      );
      if (!mounted || confirmed != true) return;
      final latin = pdf.Font.ttf(
        await rootBundle.load('assets/report_fonts/NotoSans-Regular.ttf'),
      );
      final bytes = await monthlyReport(
        language: language,
        monthLabel: label,
        month: month,
        entries: entries,
        font: language == 'ar'
            ? pdf.Font.ttf(
                await rootBundle.load(
                  'assets/report_fonts/NotoSansArabic-Regular.ttf',
                ),
              )
            : latin,
        fallback: language == 'ar' ? latin : null,
      );
      if (!mounted) return;
      await Printing.sharePdf(
        bytes: bytes,
        filename: 'ressenti-${dateKey(month).substring(0, 7)}.pdf',
        bounds: bounds,
      );
    } catch (_) {
      if (mounted) {
        ScaffoldMessenger.of(context)
            .showSnackBar(SnackBar(content: Text(t('error'))));
      }
    } finally {
      if (mounted) setState(() => exporting = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    final controller = widget.controller;
    String t(String key) => tr(controller.language, key);
    final now = DateTime.now();
    final byDate = <String, List<Map<String, dynamic>>>{};
    for (final entry in controller.entries.where((e) => e['deleted'] != 1)) {
      if (entry['data'] case {'journal_date': final String day}) {
        (byDate[day] ??= []).add(entry);
      }
    }
    final days = List.generate(
      7,
      (i) => dateKey(
        DateTime(now.year, now.month, now.day - previousWeeks * 7 - 6 + i),
      ),
    );
    List<Map<String, dynamic>> entriesFor(String day) =>
        byDate[day] ?? const [];
    List<num> ratingsFor(String day) =>
        entriesFor(day)
            .map((entry) => entry['data']['self_rating'])
            .whereType<num>()
            .toList();
    final allRatings = days.expand(ratingsFor).toList();
    double average(List<num> ratings) =>
        ratings.fold<num>(0, (a, b) => a + b) / ratings.length;
    final weeklyScore = allRatings.isEmpty ? null : average(allRatings);
    final tone = weeklyScore?.round();
    final earlierEntries = byDate.keys.any(
      (date) => date.compareTo(days.first) < 0,
    );
    final motion = MediaQuery.disableAnimationsOf(context)
        ? Duration.zero
        : const Duration(milliseconds: 260);

    return ListView(
      padding: const EdgeInsets.fromLTRB(20, 12, 20, 24),
      children: [
        SectionTitle(t('trendsTitle'), subtitle: t('trendsBody')),
        Surface(
          color: tone == null ? lavender : moodColors[tone - 1],
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Row(
                children: [
                  IconButton(
                    key: const ValueKey('previous-week'),
                    tooltip: t('previousWeek'),
                    onPressed: earlierEntries
                        ? () => changeWeek(previousWeeks + 1)
                        : null,
                    icon: const Icon(Icons.arrow_back_rounded),
                  ),
                  Expanded(
                    child: Text(
                      previousWeeks == 0
                          ? t('thisWeek')
                          : '${shortDate(context, days.first)} – ${shortDate(context, days.last)}',
                      textAlign: TextAlign.center,
                      style: const TextStyle(fontWeight: FontWeight.w700),
                    ),
                  ),
                  IconButton(
                    key: const ValueKey('next-week'),
                    tooltip: t('nextWeek'),
                    onPressed: previousWeeks == 0
                        ? null
                        : () => changeWeek(previousWeeks - 1),
                    icon: const Icon(Icons.arrow_forward_rounded),
                  ),
                ],
              ),
              const SizedBox(height: 6),
              AnimatedSwitcher(
                duration: motion,
                layoutBuilder: (current, previous) => Stack(
                  alignment: AlignmentDirectional.centerStart,
                  children: [...previous, ?current],
                ),
                child: Text(
                  weeklyScore == null
                      ? '—'
                      : '${weeklyScore.toStringAsFixed(1)} / 5',
                  key: ValueKey(previousWeeks),
                  style: Theme.of(context).textTheme.headlineLarge,
                ),
              ),
              Text('${allRatings.length} · ${t('ratings')}'),
            ],
          ),
        ),
        const SizedBox(height: 14),
        Surface(
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Text(
                t('moodChart'),
                style: Theme.of(context).textTheme.titleLarge,
              ),
              const SizedBox(height: 16),
              Row(
                children: [
                  for (final day in days)
                    Expanded(
                      child: Builder(
                        builder: (context) {
                          final ratings = ratingsFor(day);
                          final score = ratings.isEmpty
                              ? null
                              : average(ratings);
                          final selected = selectedDay == day;
                          final label = shortDate(context, day);
                          return Semantics(
                            button: true,
                            selected: selected,
                            label:
                                '$label, ${score == null ? t('none') : '${score.toStringAsFixed(1)} / 5'}',
                            child: Tooltip(
                              message:
                                  '$label · ${score == null ? t('none') : '${score.toStringAsFixed(1)} / 5'}',
                              child: InkWell(
                                key: ValueKey('trend-$day'),
                                borderRadius: BorderRadius.circular(12),
                                onTap: () => setState(() => selectedDay = day),
                                child: Column(
                                  children: [
                                    SizedBox(
                                      height: 106,
                                      child: Align(
                                        alignment: Alignment.bottomCenter,
                                        child: AnimatedContainer(
                                          duration: motion,
                                          curve: Curves.easeOutCubic,
                                          width: 22,
                                          height: score == null
                                              ? 4
                                              : score * 20,
                                          decoration: BoxDecoration(
                                            color: score == null
                                                ? const Color(0xffdfe6df)
                                                : moodAccents[score.round() -
                                                      1],
                                            border: selected
                                                ? Border.all(
                                                    color: Theme.of(context)
                                                        .colorScheme
                                                        .onSurface,
                                                    width: 2,
                                                  )
                                                : null,
                                            borderRadius: BorderRadius.circular(
                                              8,
                                            ),
                                          ),
                                        ),
                                      ),
                                    ),
                                    const SizedBox(height: 8),
                                    Text(
                                      MaterialLocalizations.of(
                                        context,
                                      ).formatDecimal(DateTime.parse(day).day),
                                      style: Theme.of(context)
                                          .textTheme
                                          .bodySmall,
                                    ),
                                  ],
                                ),
                              ),
                            ),
                          );
                        },
                      ),
                    ),
                ],
              ),
              const SizedBox(height: 14),
              Text(
                t('missingRatings'),
                style: Theme.of(context).textTheme.bodySmall,
              ),
            ],
          ),
        ),
        if (selectedDay case final day?) ...[
          const SizedBox(height: 18),
          SectionTitle(shortDate(context, day)),
          if (entriesFor(day).isEmpty) Text(t('reviewEmpty')),
          for (final entry in entriesFor(day))
            Padding(
              padding: const EdgeInsets.only(bottom: 10),
              child: EntryTile(
                entry: entry,
                language: controller.language,
                backup: controller.backup,
                onTap: () => widget.onOpen(entry),
              ),
            ),
        ],
        const SizedBox(height: 14),
        TrendInsights(
          language: controller.language,
          today: now,
          days: days,
          byDate: byDate,
          onDay: (day) => showModalBottomSheet<void>(
            context: context,
            builder: (sheetContext) => SafeArea(
              child: ListView(
                shrinkWrap: true,
                padding: const EdgeInsets.all(20),
                children: [
                  SectionTitle(shortDate(context, day)),
                  for (final entry in entriesFor(day))
                    Padding(
                      padding: const EdgeInsets.only(bottom: 8),
                      child: EntryTile(
                        entry: entry,
                        language: controller.language,
                        backup: controller.backup,
                        onTap: () {
                          Navigator.of(sheetContext).pop();
                          widget.onOpen(entry);
                        },
                      ),
                    ),
                ],
              ),
            ),
          ),
        ),
        const SizedBox(height: 14),
        Builder(
          builder: (button) => OutlinedButton.icon(
            onPressed: exporting
                ? null
                : () => exportMonth(button, DateTime.parse(days.last), byDate),
            icon: const Icon(Icons.picture_as_pdf_outlined),
            label: Text(
              '${t('monthlyReport')} · ${MaterialLocalizations.of(context).formatMonthYear(DateTime.parse(days.last))}',
            ),
          ),
        ),
      ],
    );
  }
}
