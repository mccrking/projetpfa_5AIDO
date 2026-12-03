import 'package:material_ui/material_ui.dart';

import 'words.dart';

class JournalLock extends StatefulWidget {
  final bool enabled;
  final String language;
  final Future<bool> Function() authenticate;
  final Widget child;

  const JournalLock({
    super.key,
    required this.enabled,
    required this.language,
    required this.authenticate,
    required this.child,
  });

  @override
  State<JournalLock> createState() => _JournalLockState();
}

class _JournalLockState extends State<JournalLock> with WidgetsBindingObserver {
  late bool locked = widget.enabled;
  bool authenticating = false, unavailable = false, foreground = true;

  String t(String key) => tr(widget.language, key);

  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addObserver(this);
  }

  @override
  void didUpdateWidget(covariant JournalLock oldWidget) {
    super.didUpdateWidget(oldWidget);
    if (!widget.enabled) locked = false;
  }

  @override
  void didChangeAppLifecycleState(AppLifecycleState state) {
    foreground = state == AppLifecycleState.resumed;
    if (widget.enabled &&
        !locked &&
        (state == AppLifecycleState.hidden ||
            state == AppLifecycleState.paused)) {
      FocusManager.instance.primaryFocus?.unfocus();
      setState(() => locked = true);
    }
  }

  Future<void> unlock() async {
    if (authenticating) return;
    setState(() {
      authenticating = true;
      unavailable = false;
    });
    try {
      final accepted = await widget.authenticate();
      if (mounted && accepted && foreground) setState(() => locked = false);
    } catch (_) {
      if (mounted) setState(() => unavailable = true);
    } finally {
      if (mounted) setState(() => authenticating = false);
    }
  }

  @override
  void dispose() {
    WidgetsBinding.instance.removeObserver(this);
    super.dispose();
  }

  @override
  Widget build(BuildContext context) => Stack(
    fit: StackFit.expand,
    children: [
      ExcludeSemantics(
        excluding: locked,
        child: ExcludeFocus(
          excluding: locked,
          child: IgnorePointer(ignoring: locked, child: widget.child),
        ),
      ),
      if (locked)
        Material(
          color: Theme.of(context).scaffoldBackgroundColor,
          child: SafeArea(
            child: Center(
              child: SingleChildScrollView(
                padding: const EdgeInsets.all(24),
                child: Column(
                  mainAxisSize: MainAxisSize.min,
                  children: [
                    Icon(
                      Icons.lock_outline_rounded,
                      size: 48,
                      color: Theme.of(context).colorScheme.primary,
                    ),
                    const SizedBox(height: 12),
                    Text(
                      t('journalLocked'),
                      style: Theme.of(context).textTheme.headlineSmall,
                    ),
                    if (unavailable)
                      Padding(
                        padding: const EdgeInsets.only(top: 8),
                        child: Text(
                          t('lockUnavailable'),
                          textAlign: TextAlign.center,
                        ),
                      ),
                    const SizedBox(height: 20),
                    FilledButton(
                      onPressed: authenticating ? null : unlock,
                      child: Text(t('unlockJournal')),
                    ),
                  ],
                ),
              ),
            ),
          ),
        ),
    ],
  );
}
