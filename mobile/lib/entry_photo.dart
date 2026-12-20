import 'dart:convert';
import 'dart:io';
import 'dart:typed_data';
import 'dart:ui' as ui;

import 'package:image_picker/image_picker.dart';
import 'package:material_ui/material_ui.dart';
import 'package:path/path.dart' as path;
import 'package:path_provider/path_provider.dart';

import 'design.dart';
import 'store.dart';
import 'words.dart';

class EntryPhoto extends StatefulWidget {
  final JournalStore store;
  final String owner, entryId, language;
  const EntryPhoto({
    super.key,
    required this.store,
    required this.owner,
    required this.entryId,
    required this.language,
  });

  @override
  State<EntryPhoto> createState() => _EntryPhotoState();
}

class _EntryPhotoState extends State<EntryPhoto> {
  Uint8List? photo;
  bool busy = true;
  String t(String key) => tr(widget.language, key);
  String get storageKey => JournalStore.photoKey(widget.entryId);

  @override
  void initState() {
    super.initState();
    load();
  }

  Future<void> load() => work(() async {
    final data = await widget.store.readDraft(widget.owner, storageKey);
    if (mounted) {
      setState(
        () =>
            photo = data == null ? null : base64Decode(data['image'] as String),
      );
    }
  });

  Future<void> work(Future<void> Function() action) async {
    setState(() => busy = true);
    try {
      await action();
    } catch (_) {
      if (mounted) {
        ScaffoldMessenger.of(context)
            .showSnackBar(SnackBar(content: Text(t('error'))));
      }
    } finally {
      if (mounted) setState(() => busy = false);
    }
  }

  Future<void> pick() => work(() async {
    final selected = await ImagePicker().pickImage(
      source: ImageSource.gallery,
      maxWidth: 768,
      maxHeight: 768,
      imageQuality: 78,
      requestFullMetadata: false,
    );
    if (selected == null) return;
    Uint8List? original;
    try {
      if (await selected.length() <= 1024 * 1024 && mounted) {
        original = await selected.readAsBytes();
      }
    } finally {
      final temporary = await getTemporaryDirectory();
      final file = File(selected.path);
      if (await file.exists() &&
          path.isWithin(
            await temporary.resolveSymbolicLinks(),
            await file.resolveSymbolicLinks(),
          )) {
        await file.delete();
      }
    }
    if (!mounted) return;
    if (original == null) {
      ScaffoldMessenger.of(context)
          .showSnackBar(SnackBar(content: Text(t('photoTooLarge'))));
      return;
    }
    final codec = await ui.instantiateImageCodec(
      original,
      targetWidth: 768,
      allowUpscaling: false,
    );
    final frame = await codec.getNextFrame();
    try {
      // Re-encoding drops GPS and other image metadata before storage.
      final clean = (await frame.image.toByteData(
        format: ui.ImageByteFormat.png,
      ))!.buffer.asUint8List();
      if (clean.length > 1024 * 1024) {
        if (mounted) {
          ScaffoldMessenger.of(context)
              .showSnackBar(SnackBar(content: Text(t('photoTooLarge'))));
        }
        return;
      }
      await widget.store.savePhoto(widget.owner, widget.entryId, clean);
      if (mounted) setState(() => photo = clean);
    } finally {
      frame.image.dispose();
      codec.dispose();
    }
  });

  @override
  Widget build(BuildContext context) => Surface(
    child: Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        SectionTitle(t('entryPhoto'), subtitle: t('photoLocal')),
        if (photo case final bytes?)
          Image.memory(
            bytes,
            fit: BoxFit.contain,
            height: 180,
            semanticLabel: t('entryPhoto'),
          ),
        Wrap(
          spacing: 8,
          children: [
            TextButton.icon(
              onPressed: busy ? null : pick,
              icon: const Icon(Icons.add_photo_alternate_outlined),
              label: Text(t('addPhoto')),
            ),
            if (photo != null)
              TextButton(
                onPressed: busy
                    ? null
                    : () => work(() async {
                        await widget.store.deleteDraft(
                          widget.owner,
                          storageKey,
                        );
                        if (mounted) setState(() => photo = null);
                      }),
                child: Text(t('removePhoto')),
              ),
          ],
        ),
      ],
    ),
  );
}
