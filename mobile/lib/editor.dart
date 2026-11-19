import 'package:material_ui/material_ui.dart';

import 'controller.dart';
import 'words.dart';

class EntryEditor extends StatefulWidget {
  final JournalController controller;
  final Map<String, dynamic>? entry;
  const EntryEditor({super.key, required this.controller, this.entry});
  @override
  State<EntryEditor> createState() => _EntryEditorState();
}

class _EntryEditorState extends State<EntryEditor> {
  final form = GlobalKey<FormState>();
  late TextEditingController title, body, tags;
  late String language;
  late DateTime day;
  int? mood, stress, energy;
  late Set<String> emotions;
  bool saving = false;
  String t(String key) => tr(widget.controller.language, key);
  @override
  void initState() {
    super.initState();
    final data = widget.entry?['data'] ?? {};
    title = TextEditingController(text: data['title']);
    body = TextEditingController(text: data['text']);
    tags = TextEditingController(
      text: (data['tags'] as List? ?? []).join(', '),
    );
    language = data['language'] ?? widget.controller.language;
    day = DateTime.parse(
      data['journal_date'] ?? DateTime.now().toIso8601String(),
    );
    mood = data['self_rating'];
    stress = data['stress'];
    energy = data['energy'];
    emotions = Set<String>.from(data['declared_emotions'] ?? []);
  }

  @override
  void dispose() {
    title.dispose();
    body.dispose();
    tags.dispose();
    super.dispose();
  }

  Widget rating(
    String label,
    int? value,
    int max,
    void Function(int?) update,
  ) => DropdownButtonFormField<int>(
    initialValue: value,
    decoration: InputDecoration(labelText: t(label)),
    items: [
      DropdownMenuItem<int>(value: null, child: Text(t('none'))),
      for (var n = label == 'mood' ? 1 : 0; n <= max; n++)
        DropdownMenuItem(value: n, child: Text('$n')),
    ],
    onChanged: saving ? null : update,
  );
  @override
  Widget build(BuildContext context) => Scaffold(
    appBar: AppBar(title: Text(t('new'))),
    body: Form(
      key: form,
      child: ListView(
        padding: const EdgeInsets.all(20),
        children: [
          TextFormField(
            controller: title,
            maxLength: 160,
            decoration: InputDecoration(labelText: t('title')),
          ),
          DropdownButtonFormField<String>(
            initialValue: language,
            decoration: InputDecoration(labelText: t('language')),
            items: const [
              DropdownMenuItem(value: 'fr', child: Text('Français')),
              DropdownMenuItem(value: 'en', child: Text('English')),
              DropdownMenuItem(value: 'ar', child: Text('العربية')),
            ],
            onChanged: (v) => setState(() => language = v!),
          ),
          TextButton.icon(
            onPressed: saving
                ? null
                : () async {
                    final selected = await showDatePicker(
                      context: context,
                      initialDate: day,
                      firstDate: DateTime(2020),
                      lastDate: DateTime.now(),
                    );
                    if (selected != null) setState(() => day = selected);
                  },
            icon: const Icon(Icons.calendar_today_outlined),
            label: Text(day.toIso8601String().substring(0, 10)),
          ),
          TextFormField(
            controller: body,
            minLines: 8,
            maxLines: 16,
            maxLength: 20000,
            textDirection: language == 'ar'
                ? TextDirection.rtl
                : TextDirection.ltr,
            validator: (v) =>
                v == null || v.trim().isEmpty ? t('required') : null,
            decoration: InputDecoration(
              labelText: t('body'),
              alignLabelWithHint: true,
            ),
          ),
          rating('mood', mood, 5, (v) => setState(() => mood = v)),
          const SizedBox(height: 16),
          rating('stress', stress, 10, (v) => setState(() => stress = v)),
          const SizedBox(height: 16),
          rating('energy', energy, 10, (v) => setState(() => energy = v)),
          const SizedBox(height: 20),
          Text(t('declared')),
          Wrap(
            spacing: 8,
            children: [
              for (final emotion in [
                'joy',
                'sadness',
                'anger',
                'fear',
                'surprise',
                'disgust',
              ])
                FilterChip(
                  label: Text(t(emotion)),
                  selected: emotions.contains(emotion),
                  onSelected: saving
                      ? null
                      : (selected) => setState(
                          () => selected
                              ? emotions.add(emotion)
                              : emotions.remove(emotion),
                        ),
                ),
            ],
          ),
          const SizedBox(height: 16),
          TextFormField(
            controller: tags,
            decoration: InputDecoration(labelText: t('tags')),
            validator: (value) {
              final list = (value ?? '')
                  .split(',')
                  .where((x) => x.trim().isNotEmpty);
              return list.length > 10 || list.any((x) => x.trim().length > 32)
                  ? t('invalid_request')
                  : null;
            },
          ),
          const SizedBox(height: 24),
          FilledButton(
            onPressed: saving
                ? null
                : () async {
                    if (!form.currentState!.validate()) return;
                    setState(() => saving = true);
                    try {
                      await widget.controller.store.save(
                        widget.controller.owner,
                        {
                          'title': title.text,
                          'text': body.text,
                          'language': language,
                          'journal_date': day.toIso8601String().substring(
                            0,
                            10,
                          ),
                          'self_rating': mood,
                          'stress': stress,
                          'energy': energy,
                          'tags': tags.text
                              .split(',')
                              .map((x) => x.trim())
                              .where((x) => x.isNotEmpty)
                              .toSet()
                              .toList(),
                          'declared_emotions': emotions.toList(),
                        },
                        existing: widget.entry,
                      );
                      if (context.mounted) Navigator.pop(context, true);
                    } catch (error) {
                      if (context.mounted) {
                        ScaffoldMessenger.of(context)
                            .showSnackBar(SnackBar(content: Text(t('error'))));
                      }
                    } finally {
                      if (mounted) setState(() => saving = false);
                    }
                  },
            child: Text(t('save')),
          ),
        ],
      ),
    ),
  );
}
