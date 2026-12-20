import 'package:material_ui/material_ui.dart';

import 'actions.dart';
import 'analysis_feedback.dart';
import 'controller.dart';
import 'design.dart';
import 'entry_photo.dart';
import 'words.dart';

class EntryDetail extends StatefulWidget {
  final JournalController controller;
  final String entryId;
  final Map? excerpt;
  final RunAction run;
  final Future<void> Function(Map<String, dynamic>) onEdit;
  final VoidCallback onPreferences;

  const EntryDetail({
    super.key,
    required this.controller,
    required this.entryId,
    required this.run,
    required this.onEdit,
    required this.onPreferences,
    this.excerpt,
  });

  @override
  State<EntryDetail> createState() => _EntryDetailState();
}

class _EntryDetailState extends State<EntryDetail> {
  bool working = false;
  JournalController get c => widget.controller;
  String t(String key) => tr(c.language, key);

  Future<void> act(
    Future<void> Function() action, {
    String? success,
    bool close = false,
  }) async {
    setState(() => working = true);
    final done = await widget.run(action, success: success);
    if (!mounted) return;
    setState(() => working = false);
    if (done && close) Navigator.pop(context);
  }

  Future<void> remove(Map<String, dynamic> entry) async {
    final confirmed = await showDialog<bool>(
      context: context,
      builder: (context) => AlertDialog(
        title: Text(t('delete')),
        content: Text(t('deleteEntryBody')),
        actions: [
          TextButton(
            onPressed: () => Navigator.pop(context, false),
            child: Text(t('cancel')),
          ),
          FilledButton(
            onPressed: () => Navigator.pop(context, true),
            child: Text(t('delete')),
          ),
        ],
      ),
    );
    if (confirmed != true || !mounted) return;
    await act(
      () async {
        await c.store.remove(c.owner, entry);
        await c.reload();
      },
      success: 'deletedNotice',
      close: true,
    );
  }

  @override
  Widget build(BuildContext context) => ListenableBuilder(
    listenable: c,
    builder: (context, _) {
      final entry = c.entries
          .where((row) => row['id'] == widget.entryId && row['deleted'] != 1)
          .firstOrNull;
      final data = entry?['data'] as Map?;
      final mood = data?['self_rating'] as int?;
      final title = (data?['title'] as String? ?? '').trim();
      final analysis = entry?['analysis'] as Map?;
      final feedback = entry?['analysis_feedback'] as Map?;
      final conflict = entry?['conflict'] == 1;
      final personal = entry == null || conflict
          ? null
          : c.personalFeeling(entry);
      return Scaffold(
        appBar: AppBar(
          title: Text(t('journal')),
          actions: [
            if (entry != null)
              PopupMenuButton<String>(
                enabled: !working,
                onSelected: (action) =>
                    action == 'edit' ? widget.onEdit(entry) : remove(entry),
                itemBuilder: (context) => [
                  PopupMenuItem(value: 'edit', child: Text(t('edit'))),
                  PopupMenuItem(value: 'delete', child: Text(t('delete'))),
                ],
              ),
          ],
        ),
        body: Center(
          child: ConstrainedBox(
            constraints: const BoxConstraints(maxWidth: 760),
            child: data == null
                ? Padding(
                    padding: const EdgeInsets.all(20),
                    child: Text(t('sourceUnavailable')),
                  )
                : ListView(
                    padding: const EdgeInsets.fromLTRB(20, 12, 20, 24),
                    children: [
                      Surface(
                        color: mood == null ? mint : moodColors[mood - 1],
                        child: Column(
                          crossAxisAlignment: CrossAxisAlignment.start,
                          children: [
                            Text(
                              shortDate(
                                context,
                                data['journal_date'] as String,
                              ),
                            ),
                            const SizedBox(height: 8),
                            Text(
                              title.isEmpty ? t('untitled') : title,
                              style: Theme.of(context).textTheme.headlineMedium,
                            ),
                            if (mood != null) ...[
                              const SizedBox(height: 12),
                              Wrap(
                                crossAxisAlignment: WrapCrossAlignment.center,
                                spacing: 8,
                                children: [
                                  Icon(
                                    moodIcons[mood - 1],
                                    color: Theme.of(context)
                                        .colorScheme
                                        .primary,
                                  ),
                                  Text(
                                    '${t('yourFeelings')} · $mood/5',
                                    style: const TextStyle(
                                      fontWeight: FontWeight.w700,
                                    ),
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
                            if (widget.excerpt case {
                              'quote': final String quote,
                            })
                              Padding(
                                padding: const EdgeInsets.only(bottom: 13),
                                child: Text(
                                  '« $quote »',
                                  style: const TextStyle(
                                    fontWeight: FontWeight.w700,
                                  ),
                                ),
                              ),
                            SelectableText.rich(
                              sourceText(
                                data['text'] as String,
                                widget.excerpt,
                              ),
                              textDirection: data['language'] == 'ar'
                                  ? TextDirection.rtl
                                  : TextDirection.ltr,
                              style: Theme.of(context).textTheme.bodyLarge,
                            ),
                            if ((data['tags'] as List? ?? []).isNotEmpty) ...[
                              const SizedBox(height: 12),
                              Wrap(
                                spacing: 9,
                                runSpacing: 5,
                                children: [
                                  for (final tag in data['tags'] as List)
                                    Chip(label: Text('#$tag')),
                                ],
                              ),
                            ],
                            if (data['sleep_hours'] case final int hours) ...[
                              const SizedBox(height: 12),
                              Text('${t('sleepHours')} · $hours'),
                            ],
                          ],
                        ),
                      ),
                      const SizedBox(height: 14),
                      EntryPhoto(
                        store: c.store,
                        owner: c.owner,
                        entryId: widget.entryId,
                        language: c.language,
                      ),
                      if (conflict) ...[
                        const SizedBox(height: 14),
                        HintCard(
                          t('conflict'),
                          icon: Icons.sync_problem_rounded,
                          action: Wrap(
                            children: [
                              TextButton(
                                onPressed: working
                                    ? null
                                    : () => act(() => c.resolve(entry!, false)),
                                child: Text(t('remote')),
                              ),
                              TextButton(
                                onPressed: working
                                    ? null
                                    : () => act(() => c.resolve(entry!, true)),
                                child: Text(t('localCopy')),
                              ),
                            ],
                          ),
                        ),
                      ],
                      const SizedBox(height: 14),
                      Surface(
                        child: Column(
                          crossAxisAlignment: CrossAxisAlignment.start,
                          children: [
                            Text(
                              t('aiReading'),
                              style: Theme.of(context).textTheme.titleLarge,
                            ),
                            const SizedBox(height: 6),
                            Text(
                              t(analysis == null ? 'noAnalysis' : 'aiNotice'),
                            ),
                            if (analysis != null) ...[
                              const SizedBox(height: 10),
                              Text(
                                '${t('declaredComparison')} · ${(data['declared_emotions'] as List? ?? const []).isEmpty ? t('none') : (data['declared_emotions'] as List).whereType<String>().map(t).join(', ')}',
                              ),
                              Text(t('detectedComparison')),
                            ],
                            if (analysis?['status'] == 'abstained')
                              Text(t('emotionAbstained')),
                            if (analysis?['context_truncated'] == true)
                              Text(t('truncated')),
                            if ((analysis?['unsupported_for_validated_display']
                                        as List? ??
                                    [])
                                .isNotEmpty)
                              Text(t('limitedSupport')),
                            if (analysis != null && data['language'] == 'ar')
                              Text(t('arabicSupport')),
                            if ((analysis?['emotions'] as List? ?? [])
                                .isNotEmpty)
                              Wrap(
                                spacing: 8,
                                children: [
                                  for (final emotion
                                      in analysis!['emotions'] as List)
                                    Chip(label: Text(t(emotion as String))),
                                ],
                              ),
                            if (analysis?['status'] != 'abstained' &&
                                analysis?['scores'] is Map)
                              ExpansionTile(
                                tilePadding: EdgeInsets.zero,
                                title: Text(t('modelScores')),
                                children: [
                                  Wrap(
                                    spacing: 8,
                                    children: [
                                      for (final score
                                          in (analysis!['scores'] as Map)
                                              .entries)
                                        if (!(analysis['unsupported_for_validated_display']
                                                    as List? ??
                                                [])
                                            .contains(score.key))
                                          Chip(
                                            label: Text(
                                              '${t(score.key as String)} ${(score.value as num).toStringAsFixed(2)}',
                                            ),
                                          ),
                                    ],
                                  ),
                                ],
                              ),
                            if (analysis != null) ...[
                              if (personal != null) ...[
                                const SizedBox(height: 16),
                                Text(
                                  t('personalSuggestion')
                                      .replaceAll(
                                        '{feeling}',
                                        t(personal.feeling),
                                      )
                                      .replaceAll(
                                        '{count}',
                                        '${personal.examples}',
                                      ),
                                  key: const ValueKey('personal-suggestion'),
                                ),
                                TextButton(
                                  onPressed: working
                                      ? null
                                      : () => act(
                                          () => c.recordAnalysisFeedback(
                                            widget.entryId,
                                            {
                                              'kind': 'correction',
                                              'emotions': [personal.feeling],
                                            },
                                          ),
                                        ),
                                  child: Text(t('personalConfirm')),
                                ),
                              ],
                              const SizedBox(height: 16),
                              AnalysisFeedback(
                                language: c.language,
                                enabled: !working,
                                canAgree: (analysis['emotions'] as List? ?? [])
                                    .isNotEmpty,
                                feedback: feedback,
                                onChanged: (value) => act(
                                  () => c.recordAnalysisFeedback(
                                    widget.entryId,
                                    value,
                                  ),
                                ),
                              ),
                            ],
                            const SizedBox(height: 12),
                            OutlinedButton.icon(
                              onPressed: working
                                  ? null
                                  : c.analysis
                                  ? () => act(() => c.analyzeEntry(entry!))
                                  : widget.onPreferences,
                              icon: const Icon(Icons.auto_awesome_outlined),
                              label: Text(
                                t(c.analysis ? 'analyze' : 'enableAnalysis'),
                              ),
                            ),
                            if (working) const LinearProgressIndicator(),
                          ],
                        ),
                      ),
                    ],
                  ),
          ),
        ),
      );
    },
  );
}

// The API reports Unicode code points. Flutter String indices count UTF-16
// units, so slice runes and verify the quote before highlighting.
TextSpan sourceText(String text, Map? excerpt) {
  if (excerpt case {
    'start': final int start,
    'end': final int end,
    'quote': final String quote,
  }) {
    final points = text.runes.toList();
    if (start >= 0 &&
        end > start &&
        end <= points.length &&
        String.fromCharCodes(points.getRange(start, end)) == quote) {
      return TextSpan(
        children: [
          TextSpan(text: String.fromCharCodes(points.take(start))),
          TextSpan(
            text: quote,
            style: const TextStyle(
              backgroundColor: Color(0xffe5efb9),
              fontWeight: FontWeight.w600,
            ),
          ),
          TextSpan(text: String.fromCharCodes(points.skip(end))),
        ],
      );
    }
  }
  return TextSpan(text: text);
}
