import 'package:material_ui/material_ui.dart';

import 'design.dart';
import 'words.dart';

Future<void> showSupport(BuildContext context, String language) =>
    showDialog<void>(
      context: context,
      builder: (context) => AlertDialog(
        title: Text(tr(language, 'supportTitle')),
        content: SingleChildScrollView(
          child: SelectableText(tr(language, 'supportBody')),
        ),
        actions: [
          TextButton(
            onPressed: () => Navigator.pop(context),
            child: Text(MaterialLocalizations.of(context).closeButtonLabel),
          ),
        ],
      ),
    );

class WellbeingView extends StatefulWidget {
  final String language;
  const WellbeingView({super.key, required this.language});

  @override
  State<WellbeingView> createState() => _WellbeingViewState();
}

class _WellbeingViewState extends State<WellbeingView>
    with SingleTickerProviderStateMixin {
  late final breathing = AnimationController(
    vsync: this,
    duration: const Duration(seconds: 19),
  );
  int groundingStep = 0;
  String t(String key) => tr(widget.language, key);

  @override
  void dispose() {
    breathing.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) => Scaffold(
    appBar: AppBar(title: Text(t('wellbeingTitle'))),
    body: ListView(
      padding: const EdgeInsets.all(20),
      children: [
        Surface(
          child: AnimatedBuilder(
            animation: breathing,
            builder: (context, _) {
              final time = breathing.value * 19;
              final active = breathing.isAnimating;
              final phase = time < 4
                  ? 'breatheIn'
                  : time < 11
                  ? 'holdBreath'
                  : 'breatheOut';
              final remaining =
                  (time < 4
                          ? 4 - time
                          : time < 11
                          ? 11 - time
                          : 19 - time)
                      .ceil();
              final size = !active || MediaQuery.disableAnimationsOf(context)
                  ? 112.0
                  : 90.0 +
                        56 *
                            (time < 4
                                ? time / 4
                                : time < 11
                                ? 1
                                : (19 - time) / 8);
              return Column(
                children: [
                  SectionTitle(
                    t('breathingTitle'),
                    subtitle: t('breathingBody'),
                  ),
                  SizedBox(
                    height: 154,
                    child: Center(
                      child: Container(
                        width: size,
                        height: size,
                        decoration: const BoxDecoration(
                          shape: BoxShape.circle,
                          gradient: LinearGradient(colors: [lavender, mint]),
                        ),
                        alignment: Alignment.center,
                        child: Text(
                          active ? '$remaining' : '4–7–8',
                          style: const TextStyle(color: ink, fontSize: 25),
                        ),
                      ),
                    ),
                  ),
                  if (active) Text(t(phase)),
                  TextButton(
                    onPressed: () => setState(() {
                      if (active) {
                        breathing.reset();
                      } else {
                        breathing.repeat();
                      }
                    }),
                    child: Text(t(active ? 'stopExercise' : 'startExercise')),
                  ),
                ],
              );
            },
          ),
        ),
        const SizedBox(height: 14),
        Surface(
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              SectionTitle(t('groundingTitle')),
              Text(t('grounding$groundingStep')),
              const SizedBox(height: 12),
              LinearProgressIndicator(value: groundingStep / 5),
              TextButton(
                onPressed: () =>
                    setState(() => groundingStep = (groundingStep + 1) % 6),
                child: Text(
                  t(
                    groundingStep == 5 ? 'restartExercise' : 'nextExerciseStep',
                  ),
                ),
              ),
            ],
          ),
        ),
        const SizedBox(height: 14),
        Surface(
          child: SectionTitle(
            t('meditationTitle'),
            subtitle: t('meditationBody'),
          ),
        ),
      ],
    ),
  );
}
