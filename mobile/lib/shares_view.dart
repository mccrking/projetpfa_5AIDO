import 'package:collection/collection.dart';
import 'package:flutter/services.dart';
import 'package:material_ui/material_ui.dart';

import 'api.dart';
import 'controller.dart';
import 'design.dart';
import 'words.dart';

class SharesView extends StatefulWidget {
  final JournalController controller;
  const SharesView({super.key, required this.controller});

  @override
  State<SharesView> createState() => _SharesViewState();
}

class _SharesViewState extends State<SharesView> {
  JournalController get c => widget.controller;
  String t(String key) => tr(c.language, key);
  List<Map> owned = [], received = [];
  bool busy = false;

  @override
  void initState() {
    super.initState();
    run(refresh);
  }

  void notify(String key) {
    if (mounted) {
      ScaffoldMessenger.of(context)
          .showSnackBar(SnackBar(content: Text(t(key))));
    }
  }

  Future<void> run(Future<void> Function() action) async {
    if (busy) return;
    setState(() => busy = true);
    try {
      await action();
    } on ApiFailure catch (error) {
      notify(switch (error.code) {
        'recipient_unavailable' || 'share_entry_changed' => error.code,
        _ => 'error',
      });
    } catch (_) {
      notify('error');
    } finally {
      if (mounted) setState(() => busy = false);
    }
  }

  Future<void> refresh() async {
    final mine = await c.api.request('GET', '/shares');
    final others = await c.api.request('GET', '/shares/received');
    if (!mounted) return;
    setState(() {
      owned = (mine['shares'] as List).whereType<Map>().toList();
      received = (others['shares'] as List).whereType<Map>().toList();
    });
  }

  Future<void> create() async {
    final request = await showDialog<Map<String, dynamic>>(
      context: context,
      builder: (_) => _ShareSelection(controller: c),
    );
    if (request == null || !mounted) return;
    final identifiers = (request['entries'] as List).cast<String>().toSet();
    final selection = {
      for (final entry in c.entries)
        if (identifiers.contains(entry['id'])) entry['id']: entry['data'],
    };
    await run(() async {
      await c.synchronize();
      final versions = <Map<String, dynamic>>[];
      for (final id in identifiers) {
        final entry = c.entries
            .where((entry) => entry['deleted'] != 1 && entry['id'] == id)
            .firstOrNull;
        if (entry == null ||
            !const DeepCollectionEquality().equals(
              entry['data'],
              selection[id],
            )) {
          throw const ApiFailure('share_entry_changed');
        }
        versions.add({'id': id, 'version': entry['version']});
      }
      final share = await c.api.request('POST', '/shares', {
        ...request,
        'entries': versions,
      });
      if (!mounted) return;
      if (share['token'] case final String token) {
        final api = Uri.parse(c.api.dio.options.baseUrl);
        final link = api.resolve('/shared').replace(fragment: token);
        await showDialog<void>(
          context: context,
          builder: (dialogContext) => AlertDialog(
            title: Text(t('sharePublic')),
            content: Column(
              mainAxisSize: MainAxisSize.min,
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                if (link.scheme != 'https') Text(t('shareLocal')),
                SelectableText(link.toString()),
              ],
            ),
            actions: [
              TextButton(
                onPressed: () => Navigator.pop(dialogContext),
                child: Text(t('cancel')),
              ),
              FilledButton(
                onPressed: () async {
                  await Clipboard.setData(ClipboardData(text: link.toString()));
                  if (dialogContext.mounted) Navigator.pop(dialogContext);
                  notify('shareLinkCopied');
                },
                child: Text(t('shareCopy')),
              ),
            ],
          ),
        );
      }
      await refresh();
    });
  }

  Future<void> showTrends(Map share) => run(() async {
    final result = await c.api.request(
      'GET',
      '/shares/received/${share['id']}',
    );
    if (!mounted) return;
    final rows = (result['trends'] as List).whereType<Map>().toList();
    await showDialog<void>(
      context: context,
      builder: (context) => SimpleDialog(
        title: Text(t('shareReceived')),
        children: [
          if (rows.isEmpty)
            Padding(
              padding: const EdgeInsets.all(16),
              child: Text(t('reviewEmpty')),
            ),
          for (final row in rows)
            ListTile(
              title: Text(shortDate(context, row['journal_date'] as String)),
              subtitle: Text(
                [
                  for (final (field, label) in [
                    ('self_rating', 'mood'),
                    ('stress', 'stress'),
                    ('energy', 'energy'),
                    ('sleep_hours', 'sleepHours'),
                  ])
                    if (row[field] case final num value)
                      '${t(label)} · ${value.toStringAsFixed(1)}',
                ].join('\n'),
              ),
            ),
        ],
      ),
    );
  });

  String expiry(BuildContext context, Map share) {
    final date = DateTime.parse(share['expires_at'] as String).toLocal();
    return '${shortDate(context, dateKey(date))} · ${TimeOfDay.fromDateTime(date).format(context)}';
  }

  @override
  Widget build(BuildContext context) => Scaffold(
    appBar: AppBar(title: Text(t('shareTitle'))),
    body: ListView(
      padding: const EdgeInsets.all(20),
      children: [
        if (c.backup)
          FilledButton(
            onPressed: busy ? null : create,
            child: Text(t('shareNew')),
          )
        else
          Text(t('shareRequiresBackup')),
        TextButton.icon(
          icon: const Icon(Icons.copy_rounded),
          label: Text(t('shareCopyCode')),
          onPressed: () async {
            await Clipboard.setData(ClipboardData(text: c.owner));
            notify('shareCodeCopied');
          },
        ),
        const SizedBox(height: 20),
        SectionTitle(t('shareOwned')),
        if (owned.isEmpty) Text(t('none')),
        for (final share in owned)
          ListTile(
            title: Text(
              t(share['mode'] == 'trends' ? 'shareTrends' : 'sharePublic'),
            ),
            subtitle: Text(expiry(context, share)),
            trailing: IconButton(
              tooltip: t('shareRevoke'),
              onPressed: busy
                  ? null
                  : () => run(() async {
                      await c.api.request('DELETE', '/shares/${share['id']}');
                      await refresh();
                    }),
              icon: const Icon(Icons.link_off_rounded),
            ),
          ),
        const SizedBox(height: 16),
        SectionTitle(t('shareReceived')),
        if (received.isEmpty) Text(t('none')),
        for (final share in received)
          ListTile(
            title: Text(expiry(context, share)),
            trailing: const Icon(Icons.chevron_right),
            onTap: busy ? null : () => showTrends(share),
          ),
      ],
    ),
  );
}

class _ShareSelection extends StatefulWidget {
  final JournalController controller;
  const _ShareSelection({required this.controller});

  @override
  State<_ShareSelection> createState() => _ShareSelectionState();
}

class _ShareSelectionState extends State<_ShareSelection> {
  final entries = <String>{};
  final recipient = TextEditingController();
  bool trends = false;
  String t(String key) => tr(widget.controller.language, key);

  @override
  void dispose() {
    recipient.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) => AlertDialog(
    title: Text(t('shareNew')),
    content: SizedBox(
      width: 440,
      child: SingleChildScrollView(
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          mainAxisSize: MainAxisSize.min,
          children: [
            Text(t('shareConsent')),
            SwitchListTile(
              contentPadding: EdgeInsets.zero,
              title: Text(t('shareTrends')),
              value: trends,
              onChanged: (enabled) => setState(() => trends = enabled),
            ),
            Text(t(trends ? 'shareTrendsNotice' : 'shareEntriesNotice')),
            if (trends)
              TextField(
                controller: recipient,
                autocorrect: false,
                enableSuggestions: false,
                decoration: InputDecoration(labelText: t('shareRecipient')),
                onChanged: (_) => setState(() {}),
              ),
            for (final entry in widget.controller.entries.where(
              (entry) => entry['deleted'] != 1 && entry['data'] != null,
            ))
              CheckboxListTile(
                contentPadding: EdgeInsets.zero,
                title: Text(
                  (entry['data']['title'] as String).trim().isEmpty
                      ? t('untitled')
                      : entry['data']['title'] as String,
                ),
                subtitle: Text(
                  shortDate(context, entry['data']['journal_date'] as String),
                ),
                value: entries.contains(entry['id']),
                onChanged:
                    !entries.contains(entry['id']) && entries.length >= 31
                    ? null
                    : (selected) => setState(() {
                        final id = entry['id'] as String;
                        if (selected == true) {
                          entries.add(id);
                        } else {
                          entries.remove(id);
                        }
                      }),
              ),
          ],
        ),
      ),
    ),
    actions: [
      TextButton(
        onPressed: () => Navigator.pop(context),
        child: Text(t('cancel')),
      ),
      FilledButton(
        onPressed:
            entries.isEmpty ||
                (trends &&
                    !RegExp(r'^[0-9a-fA-F-]{36}$')
                        .hasMatch(recipient.text.trim()))
            ? null
            : () => Navigator.pop(context, {
                'entries': entries.toList(),
                if (trends) 'recipient_id': recipient.text.trim(),
              }),
        child: Text(t('shareNew')),
      ),
    ],
  );
}
