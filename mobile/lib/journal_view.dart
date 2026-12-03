import 'package:material_ui/material_ui.dart';

import 'controller.dart';
import 'design.dart';
import 'words.dart';

class JournalView extends StatefulWidget {
  final JournalController controller;
  final bool busy;
  final ValueChanged<int?> onWrite;
  final VoidCallback onGratitude;
  final ValueChanged<Map<String, dynamic>> onOpen;
  final ValueChanged<Map<String, dynamic>> onConflict;

  const JournalView({
    super.key,
    required this.controller,
    required this.busy,
    required this.onWrite,
    required this.onGratitude,
    required this.onOpen,
    required this.onConflict,
  });

  @override
  State<JournalView> createState() => _JournalViewState();
}

class _JournalViewState extends State<JournalView> {
  String filter = '';
  int days = 0;

  @override
  Widget build(BuildContext context) {
    final c = widget.controller;
    String t(String key) => tr(c.language, key);
    final query = filter.trim().toLowerCase();
    final now = DateTime.now();
    final todayKey = dateKey(now);
    final firstDay = dateKey(DateTime(now.year, now.month, now.day - days + 1));
    final todayRatings = <int>[];
    for (final entry in c.entries) {
      final data = entry['data'] as Map?;
      if (entry['deleted'] != 1 &&
          data?['journal_date'] == todayKey &&
          data?['self_rating'] is int) {
        todayRatings.add(data!['self_rating'] as int);
      }
    }
    final mood = todayRatings.isEmpty
        ? null
        : (todayRatings.reduce((a, b) => a + b) / todayRatings.length).round();
    final rows = c.entries.where((entry) {
      final data = entry['data'] as Map?;
      final date = data?['journal_date'] as String?;
      if (days != 0 &&
          date != null &&
          (date.compareTo(firstDay) < 0 || date.compareTo(todayKey) > 0)) {
        return false;
      }
      if (query.isEmpty) return true;
      if (data == null) return false;
      return [
        data['title'],
        data['text'],
        ...(data['tags'] as List? ?? []),
      ].whereType<String>().any((value) => value.toLowerCase().contains(query));
    }).toList();
    final today = MaterialLocalizations.of(context).formatFullDate(now);
    return ListView.builder(
      padding: const EdgeInsets.fromLTRB(20, 12, 20, 24),
      itemCount: rows.length + (rows.isEmpty ? 2 : 1),
      itemBuilder: (context, index) {
        if (index == 0) {
          return Column(
            crossAxisAlignment: CrossAxisAlignment.stretch,
            children: [
              JournalHero(
                date: today,
                title: t('todayTitle'),
                mood: mood,
                action: FilledButton.icon(
                  key: const ValueKey('write-entry'),
                  onPressed: widget.busy ? null : () => widget.onWrite(null),
                  style: FilledButton.styleFrom(
                    backgroundColor: mood == null
                        ? const Color(0xffd7f4ce)
                        : moodColors[mood - 1],
                    foregroundColor: ink,
                  ),
                  icon: const Icon(Icons.edit_outlined),
                  label: Text(t('new')),
                ),
                shortcut: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text(
                      t('startWithMood'),
                      style: const TextStyle(
                        color: Colors.white,
                        fontWeight: FontWeight.w600,
                      ),
                    ),
                    const SizedBox(height: 9),
                    ConstrainedBox(
                      constraints: const BoxConstraints(maxWidth: 350),
                      child: MoodPicker(
                        language: c.language,
                        value: null,
                        compact: true,
                        onChanged: widget.busy ? null : widget.onWrite,
                      ),
                    ),
                  ],
                ),
              ),
              const SizedBox(height: 12),
              OutlinedButton.icon(
                onPressed: widget.busy ? null : widget.onGratitude,
                icon: const Icon(Icons.favorite_border_rounded),
                label: Text(t('gratitudeTitle')),
              ),
              const SizedBox(height: 20),
              SectionTitle(t('journal')),
              TextField(
                onChanged: (value) => setState(() => filter = value),
                textInputAction: TextInputAction.search,
                decoration: InputDecoration(
                  prefixIcon: const Icon(Icons.search_rounded),
                  hintText: t('search'),
                ),
              ),
              const SizedBox(height: 8),
              Wrap(
                spacing: 8,
                children: [
                  for (final (range, label) in [
                    (0, 'allEntries'),
                    (7, 'thisWeek'),
                    (30, 'last30'),
                  ])
                    ChoiceChip(
                      label: Text(t(label)),
                      selected: days == range,
                      onSelected: (_) => setState(() => days = range),
                    ),
                ],
              ),
              const SizedBox(height: 14),
            ],
          );
        }
        if (rows.isEmpty) {
          final filtered = query.isNotEmpty || days != 0;
          return EmptyView(
            title: t(filtered ? 'noSearch' : 'empty'),
            description: t(filtered ? 'noSearchBody' : 'emptyBody'),
          );
        }
        final entry = rows[index - 1];
        return Padding(
          padding: const EdgeInsets.only(bottom: 10),
          child: EntryTile(
            entry: entry,
            language: c.language,
            backup: c.backup,
            onTap: widget.busy
                ? null
                : () {
                    if (entry['deleted'] == 1) {
                      widget.onConflict(entry);
                    } else {
                      widget.onOpen(entry);
                    }
                  },
          ),
        );
      },
    );
  }
}

class EntryTile extends StatelessWidget {
  final Map<String, dynamic> entry;
  final String language;
  final bool backup;
  final VoidCallback? onTap;

  const EntryTile({
    super.key,
    required this.entry,
    required this.language,
    required this.backup,
    this.onTap,
  });

  @override
  Widget build(BuildContext context) {
    String t(String key) => tr(language, key);
    final data = entry['data'] as Map?;
    final mood = data?['self_rating'] as int?;
    final title = (data?['title'] as String? ?? '').trim();
    final conflict = entry['conflict'] == 1;
    final date = data?['journal_date'] as String?;
    final tags = (data?['tags'] as List? ?? []).take(3);
    final tint = mood == null ? mint : moodColors[mood - 1];
    final theme = Theme.of(context);
    return Material(
      color: theme.brightness == Brightness.dark
          ? theme.colorScheme.surfaceContainer
          : Colors.white,
      shape: RoundedRectangleBorder(
        borderRadius: BorderRadius.circular(20),
        side: BorderSide(color: theme.colorScheme.outlineVariant),
      ),
      clipBehavior: Clip.antiAlias,
      child: InkWell(
        onTap: onTap,
        child: Padding(
          padding: const EdgeInsets.all(15),
          child: Row(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Tooltip(
                message: mood == null
                    ? t('none')
                    : '${t('yourFeelings')} · $mood/5',
                child: Container(
                  width: 44,
                  height: 44,
                  decoration: BoxDecoration(
                    color: tint,
                    borderRadius: BorderRadius.circular(14),
                  ),
                  child: Icon(
                    mood == null ? Icons.notes_rounded : moodIcons[mood - 1],
                    color: mood == null ? ink : moodAccents[mood - 1],
                    size: 24,
                  ),
                ),
              ),
              const SizedBox(width: 13),
              Expanded(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    if (date != null)
                      Text(
                        shortDate(context, date),
                        style: Theme.of(context).textTheme.bodySmall,
                      ),
                    Text(
                      title.isNotEmpty
                          ? title
                          : t(data == null ? 'conflict' : 'untitled'),
                      maxLines: 2,
                      overflow: TextOverflow.ellipsis,
                      style: Theme.of(context).textTheme.titleMedium
                          ?.copyWith(fontWeight: FontWeight.w700),
                    ),
                    if (data != null) ...[
                      const SizedBox(height: 4),
                      Text(
                        data['text'] as String,
                        maxLines: 2,
                        overflow: TextOverflow.ellipsis,
                        textDirection: data['language'] == 'ar'
                            ? TextDirection.rtl
                            : TextDirection.ltr,
                      ),
                    ],
                    const SizedBox(height: 7),
                    Wrap(
                      spacing: 8,
                      runSpacing: 3,
                      children: [
                        Text(
                          t(
                            conflict
                                ? 'conflict'
                                : !backup
                                ? 'onDevice'
                                : entry['pending'] == 1
                                ? 'local'
                                : 'synced',
                          ),
                          style: Theme.of(context).textTheme.bodySmall,
                        ),
                        for (final tag in tags)
                          Text(
                            '#$tag',
                            style: Theme.of(context).textTheme.bodySmall,
                          ),
                      ],
                    ),
                  ],
                ),
              ),
              const SizedBox(width: 5),
              Icon(
                Icons.chevron_right_rounded,
                color: theme.colorScheme.onSurfaceVariant,
              ),
            ],
          ),
        ),
      ),
    );
  }
}
