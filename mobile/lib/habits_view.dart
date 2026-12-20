import 'package:material_ui/material_ui.dart';

import 'controller.dart';
import 'design.dart';
import 'trend_insights.dart';
import 'words.dart';

class HabitsView extends StatefulWidget {
  final JournalController controller;
  const HabitsView({super.key, required this.controller});

  @override
  State<HabitsView> createState() => _HabitsViewState();
}

class _HabitsViewState extends State<HabitsView> {
  static const key = 'habits';
  static const fields = [
    ('habitWater', 40),
    ('habitActivity', 1440),
    ('habitSleep', 24),
  ];
  final goal = List.generate(3, (_) => TextEditingController());
  final actual = List.generate(3, (_) => TextEditingController());
  final form = GlobalKey<FormState>();
  late final owner = widget.controller.owner;
  late final today = DateTime.now();
  late final day = dateKey(today);
  Map<String, dynamic>? history;
  bool saving = false;
  String t(String name) => tr(widget.controller.language, name);

  @override
  void initState() {
    super.initState();
    load();
  }

  Future<void> load() async {
    try {
      final data = await widget.controller.store.readDraft(owner, key) ?? {};
      if (!mounted) return;
      final days = Map<String, dynamic>.from(data['days'] as Map? ?? {});
      final recorded = days[day] as List? ?? const [];
      final targets = data['targets'] as List? ?? const [];
      for (var i = 0; i < fields.length; i++) {
        goal[i].text = i < targets.length ? targets[i]?.toString() ?? '' : '';
        actual[i].text = i < recorded.length
            ? recorded[i]?.toString() ?? ''
            : '';
      }
      if (actual[2].text.isEmpty && recorded.isEmpty) {
        final sleeps = widget.controller.entries
            .where(
              (entry) =>
                  entry['deleted'] != 1 &&
                  entry['data']?['journal_date'] == day,
            )
            .map((entry) => entry['data']['sleep_hours'])
            .whereType<int>();
        actual[2].text = sleeps.firstOrNull?.toString() ?? '';
      }
      setState(() => history = days);
    } catch (_) {
      if (mounted) {
        ScaffoldMessenger.of(context)
            .showSnackBar(SnackBar(content: Text(t('error'))));
      }
    }
  }

  Future<void> save() async {
    if (!(form.currentState?.validate() ?? false)) return;
    setState(() => saving = true);
    final targets = goal
        .map((field) => int.tryParse(field.text.trim()))
        .toList();
    final values = actual
        .map((field) => int.tryParse(field.text.trim()))
        .toList();
    final days = {...history!};
    if (values.every((value) => value == null)) {
      days.remove(day);
    } else {
      days[day] = values;
    }
    try {
      await widget.controller.store.saveDraft(owner, key, {
        'targets': targets,
        'days': days,
      });
      if (!mounted) return;
      setState(() => history = days);
      ScaffoldMessenger.of(context)
          .showSnackBar(SnackBar(content: Text(t('savedNotice'))));
    } catch (_) {
      if (mounted) {
        ScaffoldMessenger.of(context)
            .showSnackBar(SnackBar(content: Text(t('error'))));
      }
    } finally {
      if (mounted) setState(() => saving = false);
    }
  }

  @override
  void dispose() {
    for (final input in [...goal, ...actual]) {
      input.dispose();
    }
    super.dispose();
  }

  Widget input(int index, TextEditingController controller) {
    final (label, maximum) = fields[index];
    return Padding(
      padding: const EdgeInsets.only(bottom: 8),
      child: TextFormField(
        controller: controller,
        keyboardType: TextInputType.number,
        enabled: !saving,
        decoration: InputDecoration(
          labelText: t(label),
          helperText: '0–$maximum',
        ),
        validator: (value) {
          if (value == null || value.trim().isEmpty) return null;
          final number = int.tryParse(value.trim());
          return number != null && number >= 0 && number <= maximum
              ? null
              : '0–$maximum';
        },
      ),
    );
  }

  @override
  Widget build(BuildContext context) => Scaffold(
    appBar: AppBar(title: Text(t('habitsTitle'))),
    body: history == null
        ? Center(
            child: TextButton(onPressed: load, child: Text(t('refresh'))),
          )
        : Form(
            key: form,
            child: ListView(
              padding: const EdgeInsets.all(20),
              children: [
                SectionTitle(t('habitToday')),
                for (var i = 0; i < fields.length; i++) input(i, actual[i]),
                const SizedBox(height: 14),
                SectionTitle(t('habitGoals')),
                for (var i = 0; i < fields.length; i++) input(i, goal[i]),
                FilledButton(
                  onPressed: saving ? null : save,
                  child: Text(t('save')),
                ),
                const SizedBox(height: 18),
                SectionTitle(t('habitHistory')),
                for (var offset = 0; offset < 7; offset++)
                  if (history![dateKey(
                        DateTime(today.year, today.month, today.day - offset),
                      )]
                      case final List values)
                    dayTile(
                      dateKey(
                        DateTime(today.year, today.month, today.day - offset),
                      ),
                      values,
                    ),
              ],
            ),
          ),
  );

  Widget dayTile(String date, List values) {
    final targets = goal.map((field) => int.tryParse(field.text)).toList();
    final mood = meanValues(
      widget.controller.entries
          .where(
            (entry) =>
                entry['deleted'] != 1 && entry['data']?['journal_date'] == date,
          )
          .map((entry) => entry['data']['self_rating'])
          .whereType<num>(),
    );
    return ListTile(
      title: Text(shortDate(context, date)),
      subtitle: Text(
        [
          for (var i = 0; i < fields.length; i++)
            if (values[i] case final int measure)
              '${t(fields[i].$1)} · $measure${targets[i] != null && measure >= targets[i]! ? ' ✓' : ''}',
          if (mood != null)
            '${t('yourFeelings')} · ${mood.toStringAsFixed(1)}/5',
        ].join('\n'),
      ),
    );
  }
}
