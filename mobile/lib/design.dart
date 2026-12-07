import 'package:flutter/services.dart';
import 'package:material_ui/material_ui.dart';

import 'words.dart';

const ink = Color(0xff193e34);
const muted = Color(0xff64746d);
const canvas = Color(0xfffaf7f3);
const mint = Color(0xffdff5e9);
const lavender = Color(0xfff0e7ff);
const moodColors = [
  Color(0xffede0ff),
  Color(0xffdceaff),
  Color(0xffffedc5),
  Color(0xffcef3ea),
  Color(0xffffdfc5),
];
const moodAccents = [
  Color(0xff7d4bb5),
  Color(0xff3e6cb8),
  Color(0xff997008),
  Color(0xff1b806e),
  Color(0xffac531f),
];
const moodGradients = [
  [Color(0xff32244f), Color(0xff674b92)],
  [Color(0xff182f58), Color(0xff326795)],
  [Color(0xff493315), Color(0xff78571f)],
  [Color(0xff123c35), Color(0xff236b64)],
  [Color(0xff5d2e27), Color(0xff9b502f)],
];
const moodIcons = [
  Icons.sentiment_very_dissatisfied_rounded,
  Icons.sentiment_dissatisfied_rounded,
  Icons.sentiment_neutral_rounded,
  Icons.sentiment_satisfied_rounded,
  Icons.sentiment_very_satisfied_rounded,
];

ThemeData journalTheme() => ThemeData(
  useMaterial3: true,
  colorScheme: ColorScheme.fromSeed(
    seedColor: ink,
    primary: ink,
    surface: Colors.white,
  ),
  scaffoldBackgroundColor: canvas,
  appBarTheme: const AppBarTheme(
    backgroundColor: canvas,
    surfaceTintColor: Colors.transparent,
    foregroundColor: ink,
    centerTitle: false,
  ),
  textTheme: const TextTheme(
    headlineLarge: TextStyle(
      fontSize: 32,
      fontWeight: FontWeight.w700,
      height: 1.18,
      color: ink,
      letterSpacing: -.9,
    ),
    headlineMedium: TextStyle(
      fontSize: 27,
      fontWeight: FontWeight.w700,
      height: 1.2,
      color: ink,
      letterSpacing: -.6,
    ),
    headlineSmall: TextStyle(
      fontSize: 23,
      fontWeight: FontWeight.w600,
      height: 1.25,
      color: ink,
    ),
    titleLarge: TextStyle(
      fontSize: 19,
      fontWeight: FontWeight.w600,
      height: 1.35,
      color: ink,
    ),
    bodyLarge: TextStyle(fontSize: 16, height: 1.6, color: ink),
    bodyMedium: TextStyle(fontSize: 14, height: 1.5, color: ink),
    bodySmall: TextStyle(fontSize: 12, height: 1.5, color: muted),
  ),
  inputDecorationTheme: InputDecorationTheme(
    filled: true,
    fillColor: const Color(0xfffafbf8),
    contentPadding: const EdgeInsets.symmetric(horizontal: 16, vertical: 17),
    border: OutlineInputBorder(
      borderRadius: BorderRadius.circular(16),
      borderSide: const BorderSide(color: Color(0xffdce3dd)),
    ),
    enabledBorder: OutlineInputBorder(
      borderRadius: BorderRadius.circular(16),
      borderSide: const BorderSide(color: Color(0xffdce3dd)),
    ),
    focusedBorder: OutlineInputBorder(
      borderRadius: BorderRadius.circular(16),
      borderSide: const BorderSide(color: ink, width: 1.5),
    ),
  ),
  filledButtonTheme: FilledButtonThemeData(
    style: FilledButton.styleFrom(
      minimumSize: const Size(48, 52),
      padding: const EdgeInsets.symmetric(horizontal: 22, vertical: 14),
      shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(16)),
    ),
  ),
  outlinedButtonTheme: OutlinedButtonThemeData(
    style: OutlinedButton.styleFrom(
      minimumSize: const Size(48, 48),
      shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(16)),
      side: const BorderSide(color: Color(0xffcfdbd3)),
    ),
  ),
  navigationBarTheme: NavigationBarThemeData(
    backgroundColor: Colors.white,
    indicatorColor: mint,
    labelTextStyle: WidgetStateProperty.resolveWith(
      (states) => TextStyle(
        fontSize: 11,
        fontWeight: states.contains(WidgetState.selected)
            ? FontWeight.w700
            : FontWeight.w400,
        color: ink,
      ),
    ),
  ),
  snackBarTheme: SnackBarThemeData(
    behavior: SnackBarBehavior.floating,
    shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(16)),
  ),
  dividerTheme: const DividerThemeData(color: Color(0xffe6eae4)),
);

ThemeData journalDarkTheme() {
  final light = journalTheme();
  final colors =
      ColorScheme.fromSeed(
        seedColor: const Color(0xff5fa78d),
        brightness: Brightness.dark,
      ).copyWith(
        surface: const Color(0xff101b1b),
        surfaceContainer: const Color(0xff182727),
      );
  return ThemeData(
    brightness: Brightness.dark,
    colorScheme: colors,
    scaffoldBackgroundColor: colors.surface,
    appBarTheme: AppBarTheme(
      backgroundColor: colors.surface,
      foregroundColor: colors.onSurface,
    ),
    textTheme: light.textTheme.apply(
      displayColor: colors.onSurface,
      bodyColor: colors.onSurface,
    ),
    filledButtonTheme: light.filledButtonTheme,
    snackBarTheme: light.snackBarTheme,
    inputDecorationTheme: light.inputDecorationTheme.copyWith(
      fillColor: colors.surfaceContainer,
      enabledBorder: OutlineInputBorder(
        borderRadius: BorderRadius.circular(16),
        borderSide: BorderSide(color: colors.outlineVariant),
      ),
      focusedBorder: OutlineInputBorder(
        borderRadius: BorderRadius.circular(16),
        borderSide: BorderSide(color: colors.primary, width: 1.5),
      ),
    ),
  );
}

class Surface extends StatelessWidget {
  final Widget child;
  final Color color;
  final EdgeInsetsGeometry padding;
  const Surface({
    super.key,
    required this.child,
    this.color = Colors.white,
    this.padding = const EdgeInsets.all(20),
  });
  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    final dark = theme.brightness == Brightness.dark;
    final colors = theme.colorScheme;
    return Material(
      color: dark
          ? (color == Colors.white
                ? colors.surfaceContainer
                : Color.alphaBlend(
                    color.withValues(alpha: .10),
                    colors.surfaceContainer,
                  ))
          : color,
      shape: RoundedRectangleBorder(
        borderRadius: BorderRadius.circular(24),
        side: BorderSide(
          color: dark ? colors.outlineVariant : const Color(0xffe4e9e1),
        ),
      ),
      clipBehavior: Clip.antiAlias,
      child: SizedBox(
        width: double.infinity,
        child: Padding(padding: padding, child: child),
      ),
    );
  }
}

class SectionTitle extends StatelessWidget {
  final String title;
  final String? subtitle;
  final Widget? trailing;
  const SectionTitle(this.title, {super.key, this.subtitle, this.trailing});
  @override
  Widget build(BuildContext context) => Padding(
    padding: const EdgeInsets.only(bottom: 16),
    child: Row(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Expanded(
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Text(title, style: Theme.of(context).textTheme.headlineSmall),
              if (subtitle != null) ...[
                const SizedBox(height: 5),
                Text(
                  subtitle!,
                  style: TextStyle(
                    color: Theme.of(context).colorScheme.onSurfaceVariant,
                    height: 1.5,
                  ),
                ),
              ],
            ],
          ),
        ),
        ?trailing,
      ],
    ),
  );
}

class HintCard extends StatelessWidget {
  final String message;
  final IconData icon;
  final Widget? action;
  const HintCard(
    this.message, {
    super.key,
    this.icon = Icons.info_outline_rounded,
    this.action,
  });
  @override
  Widget build(BuildContext context) => Surface(
    color: mint,
    padding: const EdgeInsets.all(16),
    child: Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Row(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Icon(icon, size: 20, color: Theme.of(context).colorScheme.primary),
            const SizedBox(width: 12),
            Expanded(
              child: Text(
                message,
                style: TextStyle(
                  fontSize: 13,
                  height: 1.5,
                  color: Theme.of(context).colorScheme.onSurface,
                ),
              ),
            ),
          ],
        ),
        if (action != null)
          Padding(
            padding: const EdgeInsetsDirectional.only(start: 32, top: 8),
            child: action!,
          ),
      ],
    ),
  );
}

class EmptyView extends StatelessWidget {
  final String title, description;
  final IconData icon;
  final Widget? action;
  const EmptyView({
    super.key,
    required this.title,
    required this.description,
    this.icon = Icons.menu_book_rounded,
    this.action,
  });
  @override
  Widget build(BuildContext context) => Surface(
    child: Column(
      children: [
        Container(
          padding: const EdgeInsets.all(20),
          decoration: const BoxDecoration(color: mint, shape: BoxShape.circle),
          child: Icon(icon, size: 36, color: ink),
        ),
        const SizedBox(height: 20),
        Text(
          title,
          textAlign: TextAlign.center,
          style: Theme.of(context).textTheme.titleLarge,
        ),
        const SizedBox(height: 8),
        Text(
          description,
          textAlign: TextAlign.center,
          style: TextStyle(
            color: Theme.of(context).colorScheme.onSurfaceVariant,
            height: 1.6,
          ),
        ),
        if (action != null) ...[const SizedBox(height: 20), action!],
      ],
    ),
  );
}

class MoodPicker extends StatelessWidget {
  final String language;
  final int? value;
  final ValueChanged<int>? onChanged;
  final bool compact;
  const MoodPicker({
    super.key,
    required this.language,
    required this.value,
    required this.onChanged,
    this.compact = false,
  });
  @override
  Widget build(BuildContext context) => Row(
    crossAxisAlignment: CrossAxisAlignment.start,
    children: [
      for (var n = 1; n <= 5; n++)
        Expanded(
          child: Padding(
            padding: EdgeInsets.symmetric(horizontal: compact ? 2 : 3),
            child: Semantics(
              button: true,
              selected: value == n,
              label: '${tr(language, 'mood')} $n/5, ${tr(language, 'mood$n')}',
              child: InkWell(
                key: ValueKey(compact ? 'quick-mood-$n' : 'mood-$n'),
                borderRadius: BorderRadius.circular(18),
                onTap: onChanged == null
                    ? null
                    : () {
                        HapticFeedback.selectionClick();
                        onChanged!(n);
                      },
                child: AnimatedContainer(
                  duration: MediaQuery.disableAnimationsOf(context)
                      ? Duration.zero
                      : const Duration(milliseconds: 230),
                  padding: EdgeInsets.symmetric(
                    horizontal: 3,
                    vertical: compact ? 7 : 10,
                  ),
                  decoration: BoxDecoration(
                    color: moodColors[n - 1].withValues(
                      alpha: compact || value == n ? 1 : .58,
                    ),
                    borderRadius: BorderRadius.circular(compact ? 14 : 18),
                    border: Border.all(
                      color: value == n
                          ? moodAccents[n - 1]
                          : Colors.transparent,
                      width: 1.5,
                    ),
                  ),
                  child: Column(
                    children: [
                      AnimatedScale(
                        scale: value == n ? (compact ? 1.10 : 1.16) : 1,
                        duration: MediaQuery.disableAnimationsOf(context)
                            ? Duration.zero
                            : const Duration(milliseconds: 240),
                        curve: Curves.easeOutBack,
                        child: Icon(
                          moodIcons[n - 1],
                          color: moodAccents[n - 1],
                          size: compact ? 23 : 26,
                        ),
                      ),
                      SizedBox(height: compact ? 2 : 8),
                      Text(
                        compact
                            ? MaterialLocalizations.of(context).formatDecimal(n)
                            : tr(language, 'mood$n'),
                        textAlign: TextAlign.center,
                        style: TextStyle(
                          fontSize: 11,
                          height: 1.25,
                          fontWeight: compact || value == n
                              ? FontWeight.w700
                              : FontWeight.w400,
                          color: ink,
                        ),
                      ),
                    ],
                  ),
                ),
              ),
            ),
          ),
        ),
    ],
  );
}

String shortDate(BuildContext context, String iso) =>
    MaterialLocalizations.of(context).formatMediumDate(DateTime.parse(iso));

String dateKey(DateTime date) => date.toIso8601String().substring(0, 10);

class JournalHero extends StatelessWidget {
  final String date;
  final String title;
  final Widget action;
  final Widget picker;
  final int? mood;

  const JournalHero({
    super.key,
    required this.date,
    required this.title,
    required this.action,
    required this.picker,
    this.mood,
  });

  @override
  Widget build(BuildContext context) => ClipRRect(
    borderRadius: BorderRadius.circular(28),
    child: Stack(
      children: [
        Positioned.fill(
          child: AnimatedContainer(
            duration: MediaQuery.disableAnimationsOf(context)
                ? Duration.zero
                : const Duration(milliseconds: 520),
            decoration: BoxDecoration(
              gradient: LinearGradient(
                begin: AlignmentDirectional.topStart,
                end: AlignmentDirectional.bottomEnd,
                colors: mood == null
                    ? const [
                        Color(0xff102c28),
                        Color(0xff1b5149),
                        Color(0xff30476d),
                      ]
                    : [const Color(0xff102825), ...moodGradients[mood! - 1]],
              ),
            ),
            child: TweenAnimationBuilder<double>(
              tween: Tween(begin: 0, end: 1),
              duration: MediaQuery.disableAnimationsOf(context)
                  ? Duration.zero
                  : const Duration(milliseconds: 1100),
              curve: Curves.easeOutCubic,
              builder: (context, progress, child) => CustomPaint(
                painter: _JournalLines(progress, Directionality.of(context)),
              ),
            ),
          ),
        ),
        Padding(
          padding: const EdgeInsets.fromLTRB(20, 20, 20, 19),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Text(
                date,
                style: const TextStyle(
                  color: Color(0xffd2e5d8),
                  fontSize: 13,
                  fontWeight: FontWeight.w600,
                ),
              ),
              const SizedBox(height: 9),
              ConstrainedBox(
                constraints: const BoxConstraints(maxWidth: 345),
                child: Text(
                  title,
                  style: Theme.of(context).textTheme.headlineLarge?.copyWith(
                    color: Colors.white,
                    fontSize: 34,
                    height: 1.10,
                  ),
                ),
              ),
              const SizedBox(height: 18),
              picker,
              const SizedBox(height: 12),
              action,
            ],
          ),
        ),
      ],
    ),
  );
}

class _JournalLines extends CustomPainter {
  final double progress;
  final TextDirection direction;

  const _JournalLines(this.progress, this.direction);

  @override
  void paint(Canvas canvas, Size size) {
    final end = direction == TextDirection.rtl ? .05 : .95;
    final center = Offset(
      size.width * end,
      size.height * (.27 + .07 * progress),
    );
    final glow = Rect.fromCircle(center: center, radius: 148);
    canvas.drawCircle(
      center,
      148,
      Paint()
        ..shader = RadialGradient(
          colors: [
            const Color(0xffb4d4ff).withValues(alpha: .19 * progress),
            Colors.transparent,
          ],
        ).createShader(glow),
    );
    for (var i = 0; i < 11; i++) {
      final radius = (22.0 + i * 10) * (.62 + .38 * progress);
      final bounds = Rect.fromCenter(
        center: center,
        width: radius * 2.3,
        height: radius * 2,
      );
      final paint = Paint()
        ..color = const Color(0xffd5f9e6)
            .withValues(alpha: (.11 + i * .007) * progress)
        ..style = PaintingStyle.stroke
        ..strokeWidth = 1.1;
      canvas.drawOval(bounds, paint);
    }
    canvas.drawCircle(
      center + const Offset(-26, -39),
      3,
      Paint()..color = const Color(0xffe5efb9),
    );
    canvas.drawCircle(
      center + const Offset(8, 51),
      2,
      Paint()..color = const Color(0xff9fd2b0),
    );
  }

  @override
  bool shouldRepaint(_JournalLines oldDelegate) =>
      oldDelegate.progress != progress || oldDelegate.direction != direction;
}
