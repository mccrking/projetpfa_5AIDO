import 'package:material_ui/material_ui.dart';

import 'design.dart';
import 'words.dart';

class AnalysisFeedback extends StatelessWidget {
  final String language;
  final bool enabled;
  final bool canAgree;
  final Map? feedback;
  final ValueChanged<Map<String, dynamic>?> onChanged;

  const AnalysisFeedback({
    super.key,
    required this.language,
    required this.enabled,
    required this.canAgree,
    required this.feedback,
    required this.onChanged,
  });

  String t(String key) => tr(language, key);

  Future<void> chooseEmotions(BuildContext context) async {
    final result = await showDialog<Map<String, dynamic>>(
      context: context,
      builder: (context) =>
          _FeedbackDialog(language: language, initial: feedback),
    );
    if (result != null && context.mounted) onChanged(result);
  }

  @override
  Widget build(BuildContext context) {
    final agrees = feedback?['kind'] == 'agreement';
    final corrected = feedback?['kind'] == 'correction';
    final emotions = (feedback?['emotions'] as List? ?? const [])
        .whereType<String>();
    final note = feedback?['note'] as String? ?? '';
    return Surface(
      color: corrected ? lavender : mint,
      padding: const EdgeInsets.all(16),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Text(
            t(feedback == null ? 'feedbackQuestion' : 'feedbackHeading'),
            style: Theme.of(context).textTheme.titleMedium
                ?.copyWith(fontWeight: FontWeight.w700),
          ),
          const SizedBox(height: 6),
          if (agrees)
            Text(t('feedbackAgree'), key: const ValueKey('feedback-agreement')),
          if (emotions.isNotEmpty)
            Wrap(
              spacing: 6,
              children: [
                for (final emotion in emotions) Chip(label: Text(t(emotion))),
              ],
            ),
          if (note.isNotEmpty) Text(note, key: const ValueKey('feedback-note')),
          const SizedBox(height: 4),
          Text(
            t('feedbackLocal'),
            style: Theme.of(context).textTheme.bodySmall,
          ),
          const SizedBox(height: 8),
          Wrap(
            spacing: 8,
            runSpacing: 4,
            children: [
              if (canAgree && !agrees)
                OutlinedButton.icon(
                  key: const ValueKey('agree-analysis'),
                  onPressed: enabled
                      ? () => onChanged({'kind': 'agreement'})
                      : null,
                  icon: const Icon(Icons.check_rounded),
                  label: Text(t('feedbackAgree')),
                ),
              OutlinedButton.icon(
                key: const ValueKey('correct-analysis'),
                onPressed: enabled ? () => chooseEmotions(context) : null,
                icon: const Icon(Icons.edit_outlined),
                label: Text(
                  t(corrected ? 'feedbackEdit' : 'feedbackDifferent'),
                ),
              ),
              if (feedback != null)
                TextButton(
                  onPressed: enabled ? () => onChanged(null) : null,
                  child: Text(t('feedbackRemove')),
                ),
            ],
          ),
        ],
      ),
    );
  }
}

class _FeedbackDialog extends StatefulWidget {
  final String language;
  final Map? initial;
  const _FeedbackDialog({required this.language, required this.initial});

  @override
  State<_FeedbackDialog> createState() => _FeedbackDialogState();
}

class _FeedbackDialogState extends State<_FeedbackDialog> {
  late final selected = (widget.initial?['emotions'] as List? ?? const [])
      .whereType<String>()
      .toSet();
  late final note = TextEditingController(
    text: widget.initial?['note'] as String?,
  );
  String t(String key) => tr(widget.language, key);

  @override
  void dispose() {
    note.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final ready = selected.isNotEmpty || note.text.trim().isNotEmpty;
    return AlertDialog(
      scrollable: true,
      title: Text(t('feedbackDifferent')),
      content: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        mainAxisSize: MainAxisSize.min,
        children: [
          Text(t('feedbackChoicePrompt')),
          const SizedBox(height: 10),
          Wrap(
            spacing: 7,
            runSpacing: 4,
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
                  key: ValueKey('feedback-$emotion'),
                  label: Text(t(emotion)),
                  selected: selected.contains(emotion),
                  onSelected: (value) => setState(() {
                    if (value) {
                      selected.add(emotion);
                    } else {
                      selected.remove(emotion);
                    }
                  }),
                ),
            ],
          ),
          const SizedBox(height: 12),
          TextField(
            key: const ValueKey('feedback-custom-note'),
            controller: note,
            maxLength: 120,
            textCapitalization: TextCapitalization.sentences,
            decoration: InputDecoration(labelText: t('feedbackOwnWords')),
            onChanged: (_) => setState(() {}),
          ),
        ],
      ),
      actions: [
        TextButton(
          onPressed: () => Navigator.pop(context),
          child: Text(t('cancel')),
        ),
        FilledButton(
          onPressed: !ready
              ? null
              : () => Navigator.pop(context, {
                  'kind': 'correction',
                  'emotions': selected.toList(),
                  if (note.text.trim().isNotEmpty) 'note': note.text.trim(),
                }),
          child: Text(t('feedbackSave')),
        ),
      ],
    );
  }
}
