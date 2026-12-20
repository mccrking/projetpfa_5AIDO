import 'dart:async';

import 'package:flutter/foundation.dart';
import 'package:flutter/services.dart';
import 'package:material_ui/material_ui.dart';
import 'package:speech_to_text/speech_to_text.dart';

import 'words.dart';

final _speech = SpeechToText();
VoidCallback? _statusChanged;
VoidCallback? _recognitionFailed;

Future<String?> dictateEntry(
  BuildContext context,
  String language,
  String uiLanguage,
) => showDialog<String>(
  context: context,
  barrierDismissible: false,
  builder: (_) => _DictationDialog(language, uiLanguage),
);

class _DictationDialog extends StatefulWidget {
  final String language, uiLanguage;
  const _DictationDialog(this.language, this.uiLanguage);

  @override
  State<_DictationDialog> createState() => _DictationDialogState();
}

class _DictationDialogState extends State<_DictationDialog> {
  final transcript = TextEditingController();
  bool pending = false, unavailable = false;
  String t(String key) => tr(widget.uiLanguage, key);

  @override
  void initState() {
    super.initState();
    _statusChanged = () {
      if (mounted) setState(() {});
    };
    _recognitionFailed = () {
      if (mounted) setState(() => unavailable = true);
    };
  }

  Future<void> listen() async {
    setState(() {
      pending = true;
      unavailable = false;
    });
    try {
      if (defaultTargetPlatform == TargetPlatform.android &&
          await const MethodChannel('ma.pfa.ressenti/actions')
                  .invokeMethod<bool>('localSpeechAvailable') !=
              true) {
        if (mounted) setState(() => unavailable = true);
        return;
      }
      if (!mounted) return;
      final ready = await _speech.initialize(
        onStatus: (_) => _statusChanged?.call(),
        onError: (_) => _recognitionFailed?.call(),
        options: [SpeechToText.androidNoBluetooth],
      );
      if (!mounted) return;
      if (!ready) {
        setState(() => unavailable = true);
        return;
      }
      final locales = await _speech.locales();
      if (!mounted) return;
      final region = {
        'ar': 'ar_ma',
        'fr': 'fr_fr',
        'en': 'en_us',
      }[widget.language];
      String normalized(String id) => id.toLowerCase().replaceAll('-', '_');
      final candidates = locales.where(
        (item) => normalized(item.localeId).split('_').first == widget.language,
      );
      final locale =
          candidates
              .where((item) => normalized(item.localeId) == region)
              .firstOrNull ??
          candidates.firstOrNull;
      if (locale == null) {
        setState(() => unavailable = true);
        return;
      }
      final prefix = transcript.text.trimRight();
      await _speech.listen(
        onResult: (result) {
          if (!mounted) return;
          transcript.text = [
            prefix,
            result.recognizedWords,
          ].where((part) => part.isNotEmpty).join(' ');
          setState(() {});
        },
        listenOptions: SpeechListenOptions(
          localeId: locale.localeId,
          onDevice: true,
          listenMode: ListenMode.dictation,
          listenFor: const Duration(seconds: 40),
          pauseFor: const Duration(seconds: 4),
        ),
      );
    } catch (_) {
      if (mounted) setState(() => unavailable = true);
    } finally {
      if (mounted) setState(() => pending = false);
    }
  }

  @override
  void dispose() {
    _statusChanged = null;
    _recognitionFailed = null;
    if (_speech.isListening) unawaited(_speech.cancel());
    transcript.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) => AlertDialog(
    title: Text(t('dictate')),
    content: SingleChildScrollView(
      child: Column(
        mainAxisSize: MainAxisSize.min,
        children: [
          Text(t('dictateHelp')),
          if (unavailable) Text(t('dictateUnavailable')),
          const SizedBox(height: 10),
          TextField(
            controller: transcript,
            maxLines: 4,
            maxLength: 20000,
            enabled: !_speech.isListening && !pending,
            textDirection: widget.language == 'ar'
                ? TextDirection.rtl
                : TextDirection.ltr,
            onChanged: (_) => setState(() {}),
          ),
          OutlinedButton.icon(
            onPressed: pending
                ? null
                : _speech.isListening
                ? () async {
                    await _speech.stop();
                    if (mounted) setState(() {});
                  }
                : listen,
            icon: Icon(_speech.isListening ? Icons.stop : Icons.mic_none),
            label: Text(
              t(_speech.isListening ? 'stopExercise' : 'dictateListen'),
            ),
          ),
        ],
      ),
    ),
    actions: [
      TextButton(
        onPressed: pending ? null : () => Navigator.pop(context),
        child: Text(t('cancel')),
      ),
      FilledButton(
        onPressed:
            pending || _speech.isListening || transcript.text.trim().isEmpty
            ? null
            : () => Navigator.pop(context, transcript.text.trim()),
        child: Text(t('dictateInsert')),
      ),
    ],
  );
}
