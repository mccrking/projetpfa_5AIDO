import 'package:material_ui/material_ui.dart';

import 'actions.dart';
import 'controller.dart';
import 'design.dart';
import 'words.dart';

class ReviewView extends StatefulWidget {
  final JournalController controller;
  final bool busy;
  final RunAction run;
  final VoidCallback onPreferences;
  final ValueChanged<Map> onSource;

  const ReviewView({
    super.key,
    required this.controller,
    required this.busy,
    required this.run,
    required this.onPreferences,
    required this.onSource,
  });

  @override
  State<ReviewView> createState() => _ReviewViewState();
}

class _ReviewViewState extends State<ReviewView> {
  late DateTimeRange period = recentWeek(DateTime.now());
  final question = TextEditingController();
  final search = TextEditingController();
  final reviewAnchor = GlobalKey();
  final answerAnchor = GlobalKey();
  Map<String, dynamic>? reviewResult, answer;
  final history = <({String query, Map<String, dynamic> result})>[];
  ({String query, String term, DateTimeRange period})? followUp;
  bool needsSearch = false;

  JournalController get c => widget.controller;
  String t(String key) => tr(c.language, key);

  static DateTimeRange recentWeek(DateTime now) => DateTimeRange(
    start: DateTime(now.year, now.month, now.day - 6),
    end: DateTime(now.year, now.month, now.day),
  );

  @override
  void dispose() {
    question.dispose();
    search.dispose();
    super.dispose();
  }

  Map<String, String> dates(DateTimeRange range) => {
    'start': dateKey(range.start),
    'end': dateKey(range.end),
  };

  void showResult(GlobalKey anchor) {
    WidgetsBinding.instance.addPostFrameCallback((_) {
      final target = anchor.currentContext;
      if (!mounted || target == null) return;
      Scrollable.ensureVisible(
        target,
        alignment: .03,
        duration: MediaQuery.of(target).disableAnimations
            ? Duration.zero
            : const Duration(milliseconds: 280),
        curve: Curves.easeOutCubic,
      );
    });
  }

  Future<DateTimeRange?> selectPeriod({DateTimeRange? initial}) =>
      showDateRangePicker(
        context: context,
        firstDate: DateTime(2020),
        lastDate: DateTime.now(),
        initialDateRange: initial,
        helpText: t(initial == null ? 'secondPeriod' : 'choosePeriod'),
        selectableDayPredicate: (day, start, end) =>
            start == null ||
            end != null ||
            DateTime.utc(day.year, day.month, day.day)
                    .difference(
                      DateTime.utc(start.year, start.month, start.day),
                    )
                    .inDays
                    .abs() <=
                365,
      );

  Future<void> loadReview() async {
    FocusScope.of(context).unfocus();
    await widget.run(() async {
      await c.synchronize();
      final result = await c.api.request('POST', '/review', dates(period));
      if (mounted) {
        setState(() => reviewResult = result);
        showResult(reviewAnchor);
      }
    });
  }

  Future<void> ask({DateTimeRange? comparison, bool prior = false}) async {
    final previous = prior ? followUp : null;
    if (prior && previous == null) return;
    final query = previous?.query ?? question.text.trim();
    final term = previous?.term ?? (needsSearch ? search.text.trim() : '');
    if (query.isEmpty || (!prior && needsSearch && term.isEmpty)) return;
    final reference = previous?.period ?? period;
    final start = DateTime.utc(
      reference.start.year,
      reference.start.month,
      reference.start.day,
    );
    final end = DateTime.utc(
      reference.end.year,
      reference.end.month,
      reference.end.day,
    );
    final length = end.difference(start).inDays + 1;
    final selected = prior
        ? DateTimeRange(
            start: DateTime(
              reference.start.year,
              reference.start.month,
              reference.start.day - length,
            ),
            end: DateTime(
              reference.start.year,
              reference.start.month,
              reference.start.day - 1,
            ),
          )
        : reference;
    FocusScope.of(context).unfocus();
    await widget.run(() async {
      await c.synchronize();
      final result = await c.api.request('POST', '/assistant', {
        'query': query,
        'language': c.language,
        'period': dates(selected),
        if (comparison != null) 'comparison_period': dates(comparison),
        if (term.isNotEmpty) 'search_term': term,
      });
      if (!mounted) return;
      setState(() {
        answer = result;
        if (result['status'] == 'complete') {
          followUp = result['intent'] == 'compare'
              ? null
              : (query: query, term: term, period: selected);
          history.insert(0, (query: query, result: result));
          if (history.length > 8) history.removeLast();
        }
        if (result['reason'] == 'explicit_search_term_required') {
          needsSearch = true;
        }
      });
      if (result['reason'] != 'explicit_search_term_required') {
        showResult(answerAnchor);
      }
    });
  }

  void choosePrompt(String key, {bool searchPrompt = false}) {
    setState(() {
      question.text = t(key);
      search.clear();
      needsSearch = searchPrompt;
      answer = null;
    });
  }

  Widget sources(String heading, List rows) => Column(
    crossAxisAlignment: CrossAxisAlignment.start,
    children: [
      Text(heading, style: Theme.of(context).textTheme.titleLarge),
      const SizedBox(height: 8),
      if (rows.isEmpty) Text(t('noSearch')),
      for (final row in rows.whereType<Map>())
        Padding(
          padding: const EdgeInsets.only(bottom: 8),
          child: Material(
            color: const Color(0xfff1f5ed),
            borderRadius: BorderRadius.circular(16),
            child: ListTile(
              key: ValueKey('source-${row['entry_id']}'),
              contentPadding: const EdgeInsetsDirectional.fromSTEB(
                14,
                8,
                10,
                8,
              ),
              title: Text(
                '« ${row['quote'] ?? row['text']} »',
                maxLines: 3,
                overflow: TextOverflow.ellipsis,
              ),
              subtitle: Text(t('openSource')),
              trailing: const Icon(Icons.chevron_right_rounded, color: ink),
              onTap: () => widget.onSource(row),
            ),
          ),
        ),
    ],
  );

  Widget topics(Iterable<MapEntry> values) => Wrap(
    spacing: 7,
    runSpacing: 5,
    children: [
      for (final entry in values)
        Chip(label: Text('${t(entry.key as String)} · ${entry.value}')),
    ],
  );

  Widget summary(Map result) {
    final review = result['review'] as Map? ?? const {};
    if (review['status'] == 'no_entries') {
      return EmptyView(
        title: t('reviewEmpty'),
        description: t('reviewEmptyBody'),
      );
    }
    final weeks = ((result['trends'] as Map?)?['weeks'] as List? ?? const [])
        .whereType<Map>();
    var count = 0;
    var total = 0.0;
    for (final week in weeks) {
      final notes = week['self_rating_count'] as int;
      count += notes;
      total += ((week['self_rating_mean'] as num?) ?? 0) * notes;
    }
    return Surface(
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Text(
            t('yourFeelings'),
            style: Theme.of(context).textTheme.titleLarge,
          ),
          const SizedBox(height: 6),
          Text(
            count == 0
                ? t('none')
                : '${(total / count).toStringAsFixed(1)} / 5',
            style: Theme.of(context).textTheme.headlineMedium,
          ),
          Text('$count · ${t('ratings')}'),
          const SizedBox(height: 16),
          if ((review['theme_entry_counts'] as Map? ?? const {})
              .isNotEmpty) ...[
            Text(t('themes'), style: Theme.of(context).textTheme.titleLarge),
            topics((review['theme_entry_counts'] as Map).entries),
            const SizedBox(height: 14),
          ],
          sources(t('excerpts'), review['excerpts'] as List? ?? const []),
          const SizedBox(height: 8),
          Text(t('topicNotice'), style: Theme.of(context).textTheme.bodySmall),
        ],
      ),
    );
  }

  Widget answerPanel(Map result) {
    final data = result['data'] as Map? ?? const {};
    final review = data['excerpts'] as Map?;
    final themeData = data['themes'];
    final themeRows = switch (themeData) {
      List rows => rows,
      Map group => group['themes'] as List? ?? const [],
      _ => const [],
    };
    final reason = result['reason'];
    final feedback = switch (reason) {
      'explicit_search_term_required' => t('requestSearch'),
      'second_explicit_period_required' => t('requestSecondPeriod'),
      'multiple_explicit_actions' => t('oneQuestion'),
      _ => t('abstained'),
    };
    return Surface(
      color: mint,
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Text(t('answerTitle'), style: Theme.of(context).textTheme.titleLarge),
          const SizedBox(height: 7),
          Text(result['answer'] as String? ?? feedback),
          if (identical(result, answer) && followUp != null)
            Text(
              '${shortDate(context, dateKey(followUp!.period.start))} – '
              '${shortDate(context, dateKey(followUp!.period.end))}',
            ),
          if (reason == 'second_explicit_period_required') ...[
            const SizedBox(height: 12),
            OutlinedButton.icon(
              onPressed: widget.busy
                  ? null
                  : () async {
                      final selection = await selectPeriod();
                      if (selection != null && mounted) {
                        await ask(comparison: selection);
                      }
                    },
              icon: const Icon(Icons.date_range_outlined),
              label: Text(t('secondPeriod')),
            ),
          ],
          if (themeRows.isNotEmpty) ...[
            const SizedBox(height: 12),
            topics(
              themeRows.whereType<Map>().map(
                (row) => MapEntry(row['theme'], row['entry_count']),
              ),
            ),
            Text(
              t('topicNotice'),
              style: Theme.of(context).textTheme.bodySmall,
            ),
          ],
          if (data['matches'] case final List matches) ...[
            const SizedBox(height: 12),
            sources(t('excerpts'), matches),
          ],
          if (review?['excerpts'] case final List excerpts) ...[
            const SizedBox(height: 12),
            sources(t('excerpts'), excerpts),
          ],
        ],
      ),
    );
  }

  @override
  Widget build(BuildContext context) {
    final permitted = c.analysis && c.backup;
    return ListView(
      padding: const EdgeInsets.fromLTRB(20, 12, 20, 24),
      children: [
        SectionTitle(t('reviewTitle'), subtitle: t('reviewBody')),
        if (!permitted)
          HintCard(
            t('reviewPrerequisites'),
            icon: Icons.shield_outlined,
            action: TextButton(
              onPressed: widget.onPreferences,
              child: Text(t('preferences')),
            ),
          )
        else ...[
          Surface(
            color: lavender,
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(
                  t('period'),
                  style: Theme.of(context).textTheme.titleLarge,
                ),
                const SizedBox(height: 6),
                TextButton.icon(
                  onPressed: widget.busy
                      ? null
                      : () async {
                          final selected = await selectPeriod(initial: period);
                          if (selected == null || !mounted) return;
                          setState(() {
                            period = selected;
                            answer = null;
                            reviewResult = null;
                            history.clear();
                            followUp = null;
                          });
                        },
                  icon: const Icon(Icons.calendar_today_outlined),
                  label: Text(
                    '${MaterialLocalizations.of(context).formatShortDate(period.start)} – '
                    '${MaterialLocalizations.of(context).formatShortDate(period.end)}',
                  ),
                ),
                const SizedBox(height: 12),
                FilledButton.icon(
                  onPressed: widget.busy ? null : loadReview,
                  icon: const Icon(Icons.auto_stories_outlined),
                  label: Text(t('runReview')),
                ),
              ],
            ),
          ),
          if (reviewResult case final result?) ...[
            const SizedBox(height: 14),
            KeyedSubtree(key: reviewAnchor, child: summary(result)),
          ],
          const SizedBox(height: 18),
          Surface(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.stretch,
              children: [
                Text(
                  t('exploreJournal'),
                  style: Theme.of(context).textTheme.titleLarge,
                ),
                const SizedBox(height: 10),
                Wrap(
                  spacing: 8,
                  runSpacing: 4,
                  children: [
                    for (final (label, query) in [
                      ('promptStats', 'queryStats'),
                      ('promptThemes', 'queryThemes'),
                      ('promptCompare', 'queryCompare'),
                      ('promptSearch', 'querySearch'),
                    ])
                      ActionChip(
                        label: Text(t(label)),
                        onPressed: widget.busy
                            ? null
                            : () => choosePrompt(
                                query,
                                searchPrompt: query == 'querySearch',
                              ),
                      ),
                  ],
                ),
                const SizedBox(height: 12),
                TextField(
                  controller: question,
                  maxLength: 2000,
                  maxLines: 2,
                  enabled: !widget.busy,
                  onChanged: (_) => setState(() {
                    answer = null;
                    needsSearch = false;
                    search.clear();
                  }),
                  decoration: InputDecoration(
                    labelText: t('question'),
                    hintText: t('askHint'),
                  ),
                ),
                if (needsSearch) ...[
                  TextField(
                    key: const ValueKey('assistant-search-term'),
                    controller: search,
                    maxLength: 200,
                    enabled: !widget.busy,
                    decoration: InputDecoration(labelText: t('searchTerm')),
                    onChanged: (_) => setState(() {}),
                  ),
                ],
                const SizedBox(height: 6),
                FilledButton(
                  onPressed:
                      widget.busy ||
                          question.text.trim().isEmpty ||
                          (needsSearch && search.text.trim().isEmpty)
                      ? null
                      : () => ask(),
                  child: Text(t('ask')),
                ),
              ],
            ),
          ),
          if (answer case final result?) ...[
            const SizedBox(height: 14),
            KeyedSubtree(key: answerAnchor, child: answerPanel(result)),
          ],
          if (followUp != null)
            TextButton.icon(
              onPressed: widget.busy ? null : () => ask(prior: true),
              icon: const Icon(Icons.history_rounded),
              label: Text(t('assistantEarlierPeriod')),
            ),
          if (history.any((item) => !identical(item.result, answer))) ...[
            const SizedBox(height: 14),
            Surface(
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  SectionTitle(
                    t('sessionQuestions'),
                    trailing: IconButton(
                      tooltip: t('clearQuestions'),
                      onPressed: widget.busy
                          ? null
                          : () => setState(history.clear),
                      icon: const Icon(Icons.delete_sweep_outlined),
                    ),
                  ),
                  for (final item in history)
                    if (!identical(item.result, answer))
                      ExpansionTile(
                        title: Text(
                          item.query,
                          maxLines: 2,
                          overflow: TextOverflow.ellipsis,
                        ),
                        tilePadding: EdgeInsets.zero,
                        children: [answerPanel(item.result)],
                      ),
                ],
              ),
            ),
          ],
        ],
      ],
    );
  }
}
