import 'dart:async';

import 'package:material_ui/material_ui.dart';

import 'controller.dart';
import 'design.dart';
import 'dictation.dart';
import 'journal_insights.dart';
import 'store.dart';
import 'wellbeing_view.dart';
import 'words.dart';

class EntryEditor extends StatefulWidget {
  final JournalController controller;
  final Map<String, dynamic>? entry;
  final int? initialMood;
  final Map<String, dynamic>? initialDraft;
  final bool gratitude;
  const EntryEditor({
    super.key,
    required this.controller,
    this.entry,
    this.initialMood,
    this.initialDraft,
    this.gratitude = false,
  });

  @override
  State<EntryEditor> createState() => _EntryEditorState();
}

class _EntryEditorState extends State<EntryEditor> with WidgetsBindingObserver {
  final form = GlobalKey<FormState>();
  final title = TextEditingController();
  final body = TextEditingController();
  final tags = TextEditingController();
  late String language;
  late DateTime day;
  int? mood, stress, energy, sleepHours;
  late Set<String> emotions;
  bool showDetails = false;
  bool saving = false;
  bool hasDraft = false, restoredDraft = false, draftError = false;
  int revision = 0, persistedRevision = 0;
  Timer? draftTimer;
  Future<bool>? draftWrite;
  bool get canDraft => widget.entry == null;
  bool get draftPending => revision != persistedRevision;
  JournalStore get store => widget.controller.store;
  late final owner = widget.controller.owner;
  String t(String key) => tr(widget.controller.language, key);

  @override
  void initState() {
    super.initState();
    final draft = canDraft ? widget.initialDraft : null;
    hasDraft = restoredDraft = draft != null;
    restoreFields(draft);
    if (draft != null &&
        widget.initialMood != null &&
        mood != widget.initialMood) {
      mood = widget.initialMood;
      markDraftChanged();
    }
    if (widget.gratitude && tagList.length < 10) {
      tags.text = {...tagList, t('gratitudeTag')}.join(', ');
    }
    if (canDraft) WidgetsBinding.instance.addObserver(this);
  }

  void restoreFields(Map<String, dynamic>? draft) {
    final data = draft ?? widget.entry?['data'] as Map? ?? const {};
    title.text = data['title'] as String? ?? '';
    body.text = data['text'] as String? ?? '';
    tags.text =
        data['tags_input'] as String? ??
        (data['tags'] as List? ?? []).join(', ');
    language = data['language'] as String? ?? widget.controller.language;
    day =
        DateTime.tryParse(data['journal_date'] as String? ?? '') ??
        DateTime.now();
    mood = canDraft && draft == null
        ? widget.initialMood
        : data['self_rating'] as int?;
    stress = data['stress'] as int?;
    energy = data['energy'] as int?;
    sleepHours = data['sleep_hours'] as int?;
    emotions = Set<String>.from(data['declared_emotions'] as List? ?? []);
    showDetails = false;
  }

  @override
  void dispose() {
    if (canDraft) WidgetsBinding.instance.removeObserver(this);
    draftTimer?.cancel();
    title.dispose();
    body.dispose();
    tags.dispose();
    super.dispose();
  }

  List<String> get tagList => tags.text
      .split(',')
      .map((text) => text.trim())
      .where((text) => text.isNotEmpty)
      .toSet()
      .toList();

  Map<String, dynamic> entryData() => {
    'title': title.text,
    'text': body.text,
    'language': language,
    'journal_date': dateKey(day),
    'self_rating': mood,
    'stress': stress,
    'energy': energy,
    if (sleepHours != null) 'sleep_hours': sleepHours,
    'tags': tagList,
    'declared_emotions': emotions.toList(),
  };

  void markDraftChanged() {
    if (!canDraft || saving) return;
    setState(() {
      revision++;
      draftError = false;
      restoredDraft = false;
    });
    draftTimer?.cancel();
    draftTimer = Timer(const Duration(milliseconds: 300), flushDraft);
  }

  void changeField(VoidCallback apply) {
    setState(apply);
    markDraftChanged();
  }

  Future<bool> flushDraft() {
    draftTimer?.cancel();
    if (!draftPending) return Future.value(true);
    return draftWrite ??= writeDraft();
  }

  Future<bool> writeDraft() async {
    try {
      while (draftPending) {
        final currentRevision = revision;
        final draft = {...entryData(), 'tags_input': tags.text};
        await store.saveDraft(owner, JournalStore.newEntryDraftId, draft);
        persistedRevision = currentRevision;
        hasDraft = true;
      }
      draftError = false;
      return true;
    } catch (_) {
      draftError = true;
      return false;
    } finally {
      draftWrite = null;
      if (mounted) setState(() {});
    }
  }

  @override
  void didChangeAppLifecycleState(AppLifecycleState state) {
    if (state != AppLifecycleState.resumed && !saving) unawaited(flushDraft());
  }

  Future<void> closeWithDraft() async {
    if (saving) return;
    setState(() => saving = true);
    final savedLocally = await flushDraft();
    if (!mounted) return;
    setState(() => saving = false);
    if (savedLocally) Navigator.pop(context);
  }

  Future<void> discardDraft() async {
    final confirmed = await showDialog<bool>(
      context: context,
      builder: (context) => AlertDialog(
        title: Text(t('discardDraft')),
        content: Text(t('discardBody')),
        actions: [
          TextButton(
            onPressed: () => Navigator.pop(context, false),
            child: Text(t('cancel')),
          ),
          FilledButton(
            onPressed: () => Navigator.pop(context, true),
            child: Text(t('confirm')),
          ),
        ],
      ),
    );
    if (!mounted || confirmed != true) return;
    setState(() => saving = true);
    draftTimer?.cancel();
    try {
      await draftWrite;
      await store.deleteDraft(owner, JournalStore.newEntryDraftId);
      if (!mounted) return;
      FocusScope.of(context).unfocus();
      setState(() {
        restoreFields(null);
        hasDraft = restoredDraft = draftError = false;
        persistedRevision = revision;
      });
    } catch (_) {
      if (mounted) {
        ScaffoldMessenger.of(context)
            .showSnackBar(SnackBar(content: Text(t('error'))));
      }
    } finally {
      if (mounted) setState(() => saving = false);
    }
  }

  Future<void> save() async {
    if (saving || !form.currentState!.validate()) return;
    FocusScope.of(context).unfocus();
    if (tagList.length > 10 || tagList.any((tag) => tag.length > 32)) {
      setState(() => showDetails = true);
      ScaffoldMessenger.of(context)
          .showSnackBar(SnackBar(content: Text(t('tagsLimit'))));
      return;
    }
    setState(() => saving = true);
    draftTimer?.cancel();
    try {
      await draftWrite;
      await store.save(
        owner,
        entryData(),
        existing: widget.entry,
        clearNewEntryDraft: canDraft,
      );
      if (mounted) Navigator.pop(context, true);
    } catch (error) {
      if (mounted) {
        if (canDraft) unawaited(flushDraft());
        ScaffoldMessenger.of(context)
            .showSnackBar(SnackBar(content: Text(t('error'))));
      }
    } finally {
      if (mounted) setState(() => saving = false);
    }
  }

  Future<void> insertDictation() async {
    final spoken = await dictateEntry(
      context,
      language,
      widget.controller.language,
    );
    if (spoken == null || !mounted) return;
    final combined = [
      body.text.trimRight(),
      spoken,
    ].where((text) => text.isNotEmpty).join('\n');
    if (combined.length > 20000) {
      ScaffoldMessenger.of(context)
          .showSnackBar(SnackBar(content: Text(t('error'))));
      return;
    }
    changeField(() => body.text = combined);
  }

  Future<void> chooseDate() async {
    final today = DateTime.now();
    final first = DateTime(2020);
    final selection = await showDatePicker(
      context: context,
      initialDate: day.isBefore(first) || day.isAfter(today) ? today : day,
      firstDate: first,
      lastDate: today,
    );
    if (selection != null && mounted) changeField(() => day = selection);
  }

  Widget rating(
    String key,
    int? value,
    ValueChanged<int?> onChanged, {
    int maximum = 10,
  }) => DropdownButtonFormField<int>(
    initialValue: value ?? -1,
    isExpanded: true,
    decoration: InputDecoration(labelText: t(key)),
    items: [
      DropdownMenuItem(value: -1, child: Text(t('none'))),
      for (var n = 0; n <= maximum; n++)
        DropdownMenuItem(value: n, child: Text('$n')),
    ],
    onChanged: saving
        ? null
        : (rating) => onChanged(rating == -1 ? null : rating),
  );

  @override
  Widget build(BuildContext context) => PopScope<bool>(
    canPop: !saving && !draftPending,
    onPopInvokedWithResult: (didPop, _) {
      if (!didPop && !saving && draftPending) unawaited(closeWithDraft());
    },
    child: buildEditor(context),
  );

  Widget buildEditor(BuildContext context) => Scaffold(
    appBar: AppBar(
      title: Text(
        t(
          widget.gratitude
              ? 'gratitudeTitle'
              : canDraft
              ? 'new'
              : 'edit',
        ),
      ),
      actions: [
        if (hasDraft || draftPending)
          IconButton(
            onPressed: saving ? null : discardDraft,
            tooltip: t('discardDraft'),
            icon: const Icon(Icons.delete_outline_rounded),
          ),
      ],
    ),
    body: Center(
      child: ConstrainedBox(
        constraints: const BoxConstraints(maxWidth: 760),
        child: Form(
          key: form,
          child: ListView(
            padding: const EdgeInsets.fromLTRB(20, 12, 20, 24),
            children: [
              Wrap(
                spacing: 8,
                runSpacing: 6,
                crossAxisAlignment: WrapCrossAlignment.center,
                children: [
                  TextButton.icon(
                    onPressed: saving ? null : chooseDate,
                    icon: const Icon(Icons.calendar_today_outlined, size: 18),
                    label: Text(shortDate(context, dateKey(day))),
                  ),
                  PopupMenuButton<String>(
                    tooltip: t('language'),
                    enabled: !saving,
                    onSelected: (value) => changeField(() => language = value),
                    itemBuilder: (context) => [
                      for (final (code, label) in [
                        ('fr', 'Français'),
                        ('en', 'English'),
                        ('ar', 'العربية'),
                      ])
                        CheckedPopupMenuItem(
                          value: code,
                          checked: language == code,
                          child: Text(label),
                        ),
                    ],
                    child: Padding(
                      padding: const EdgeInsets.all(12),
                      child: Text(switch (language) {
                        'ar' => 'العربية',
                        'en' => 'English',
                        _ => 'Français',
                      }),
                    ),
                  ),
                ],
              ),
              hasDraft || draftPending
                  ? Padding(
                      padding: const EdgeInsetsDirectional.fromSTEB(4, 4, 4, 8),
                      child: Semantics(
                        liveRegion: true,
                        child: Text(
                          t(
                            draftError
                                ? 'draftError'
                                : draftPending
                                ? 'draftSaving'
                                : restoredDraft
                                ? 'draftRestored'
                                : 'draftSaved',
                          ),
                          style: Theme.of(context).textTheme.bodySmall,
                        ),
                      ),
                    )
                  : const SizedBox.shrink(),
              const SizedBox(height: 8),
              Surface(
                padding: const EdgeInsets.fromLTRB(16, 16, 16, 10),
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Row(
                      children: [
                        const Icon(Icons.edit_note_rounded, size: 22),
                        const SizedBox(width: 8),
                        Expanded(
                          child: Text(
                            t('yourWords'),
                            style: Theme.of(context).textTheme.titleLarge,
                          ),
                        ),
                      ],
                    ),
                    const SizedBox(height: 8),
                    TextFormField(
                      key: const ValueKey('entry-text'),
                      controller: body,
                      onChanged: (_) => markDraftChanged(),
                      readOnly: saving,
                      minLines: 5,
                      maxLines: 13,
                      maxLength: 20000,
                      textCapitalization: TextCapitalization.sentences,
                      textDirection: language == 'ar'
                          ? TextDirection.rtl
                          : TextDirection.ltr,
                      validator: (value) =>
                          value == null || value.trim().isEmpty
                          ? t('required')
                          : null,
                      buildCounter:
                          (
                            context, {
                            required currentLength,
                            required maxLength,
                            required isFocused,
                          }) => currentLength < 19500
                          ? null
                          : Text('$currentLength / $maxLength'),
                      decoration: InputDecoration(
                        hintText: t(
                          widget.gratitude
                              ? 'gratitudePrompt'
                              : switch (mood) {
                                  1 || 2 => 'promptLow',
                                  4 || 5 => 'promptHigh',
                                  _ => 'promptMid',
                                },
                        ),
                        labelText: t('body'),
                        alignLabelWithHint: true,
                        suffixIcon: IconButton(
                          icon: const Icon(Icons.mic_none_rounded),
                          tooltip: t('dictate'),
                          onPressed: saving ? null : insertDictation,
                        ),
                      ),
                    ),
                    ListenableBuilder(
                      listenable: Listenable.merge([body, tags]),
                      builder: (context, _) {
                        final suggestions = suggestTags(
                          body.text,
                          language,
                          tagList,
                        );
                        return Column(
                          crossAxisAlignment: CrossAxisAlignment.start,
                          children: [
                            if (showsSupportPrompt(body.text)) ...[
                              const SizedBox(height: 12),
                              HintCard(
                                t('supportCue'),
                                icon: Icons.volunteer_activism_outlined,
                                action: TextButton(
                                  onPressed: () => showSupport(
                                    context,
                                    widget.controller.language,
                                  ),
                                  child: Text(t('supportTitle')),
                                ),
                              ),
                            ],
                            if (suggestions.isNotEmpty) ...[
                              Text(t('suggestedTags')),
                              Wrap(
                                spacing: 8,
                                children: [
                                  for (final tag in suggestions)
                                    ActionChip(
                                      avatar: const Icon(
                                        Icons.add_rounded,
                                        size: 16,
                                      ),
                                      label: Text(tag),
                                      onPressed: saving
                                          ? null
                                          : () => changeField(() {
                                              tags.text = [
                                                ...tagList,
                                                tag,
                                              ].join(', ');
                                            }),
                                    ),
                                ],
                              ),
                            ],
                          ],
                        );
                      },
                    ),
                  ],
                ),
              ),
              const SizedBox(height: 12),
              TweenAnimationBuilder<Color?>(
                tween: ColorTween(
                  end: mood == null ? mint : moodColors[mood! - 1],
                ),
                duration: MediaQuery.disableAnimationsOf(context)
                    ? Duration.zero
                    : const Duration(milliseconds: 270),
                builder: (context, tint, child) => Surface(
                  color: tint!,
                  padding: const EdgeInsets.all(16),
                  child: child!,
                ),
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Row(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        Expanded(
                          child: Text(
                            t('yourFeelings'),
                            style: Theme.of(context).textTheme.titleLarge,
                          ),
                        ),
                        if (mood != null)
                          Semantics(
                            label: "${t('entryMoodPrefilled')} $mood/5",
                            child: Text(
                              '$mood / 5',
                              style: Theme.of(context).textTheme.titleMedium,
                            ),
                          ),
                      ],
                    ),
                    const SizedBox(height: 5),
                    Text(
                      t('optionalMood'),
                      style: Theme.of(context).textTheme.bodySmall,
                    ),
                    const SizedBox(height: 12),
                    MoodPicker(
                      language: widget.controller.language,
                      value: mood,
                      onChanged: saving
                          ? null
                          : (value) => changeField(() => mood = value),
                    ),
                    if (mood != null)
                      TextButton(
                        onPressed: saving
                            ? null
                            : () => changeField(() => mood = null),
                        child: Text(t('clearMood')),
                      ),
                  ],
                ),
              ),
              const SizedBox(height: 12),
              Surface(
                padding: const EdgeInsets.symmetric(
                  horizontal: 16,
                  vertical: 4,
                ),
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.stretch,
                  children: [
                    ListTile(
                      key: const ValueKey('entry-details'),
                      contentPadding: EdgeInsets.zero,
                      leading: const Icon(Icons.tune_rounded),
                      title: Text(t('optionalDetails')),
                      subtitle: Text(t('optionalDetailsBody')),
                      trailing: Icon(
                        showDetails
                            ? Icons.expand_less_rounded
                            : Icons.expand_more_rounded,
                      ),
                      onTap: saving
                          ? null
                          : () => setState(() => showDetails = !showDetails),
                    ),
                    if (showDetails) ...[
                      TextFormField(
                        key: const ValueKey('entry-title'),
                        controller: title,
                        onChanged: (_) => markDraftChanged(),
                        maxLength: 160,
                        readOnly: saving,
                        textDirection: language == 'ar'
                            ? TextDirection.rtl
                            : TextDirection.ltr,
                        decoration: InputDecoration(labelText: t('title')),
                      ),
                      TextFormField(
                        controller: tags,
                        onChanged: (_) => markDraftChanged(),
                        readOnly: saving,
                        decoration: InputDecoration(labelText: t('tags')),
                      ),
                      const SizedBox(height: 12),
                      rating(
                        'stress',
                        stress,
                        (value) => changeField(() => stress = value),
                      ),
                      const SizedBox(height: 12),
                      rating(
                        'energy',
                        energy,
                        (value) => changeField(() => energy = value),
                      ),
                      const SizedBox(height: 12),
                      rating(
                        'sleepHours',
                        sleepHours,
                        (value) => changeField(() => sleepHours = value),
                        maximum: 24,
                      ),
                      const SizedBox(height: 12),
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
                                  : (selected) => changeField(() {
                                      if (selected) {
                                        emotions.add(emotion);
                                      } else {
                                        emotions.remove(emotion);
                                      }
                                    }),
                            ),
                        ],
                      ),
                      const SizedBox(height: 8),
                    ],
                  ],
                ),
              ),
            ],
          ),
        ),
      ),
    ),
    bottomNavigationBar: SafeArea(
      top: false,
      child: Padding(
        padding: const EdgeInsets.fromLTRB(20, 8, 20, 12),
        child: Row(
          mainAxisAlignment: MainAxisAlignment.center,
          children: [
            Flexible(
              child: SizedBox(
                width: 720,
                child: FilledButton.icon(
                  onPressed: saving ? null : save,
                  icon: saving
                      ? const SizedBox.square(
                          dimension: 18,
                          child: CircularProgressIndicator(strokeWidth: 2),
                        )
                      : const Icon(Icons.check_rounded),
                  label: Text(t('save')),
                ),
              ),
            ),
          ],
        ),
      ),
    ),
  );
}
