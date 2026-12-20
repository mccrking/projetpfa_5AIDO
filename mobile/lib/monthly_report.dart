import 'dart:typed_data';

import 'package:pdf/pdf.dart';
import 'package:pdf/widgets.dart' as pdf;

import 'design.dart';
import 'trend_insights.dart';
import 'words.dart';

const _fields = [
  ('self_rating', 'reportMood'),
  ('stress', 'reportStress'),
  ('energy', 'reportEnergy'),
  ('sleep_hours', 'reportSleep'),
];

Future<Uint8List> monthlyReport({
  required String language,
  required String monthLabel,
  required DateTime month,
  required Map<String, List<Map<String, dynamic>>> entries,
  required pdf.Font font,
  pdf.Font? fallback,
}) async {
  String t(String key) => tr(language, key);
  final monthPrefix = dateKey(DateTime(month.year, month.month))
      .substring(0, 7);
  final dates =
      entries.keys.where((date) => date.startsWith('$monthPrefix-')).toList()
        ..sort();
  final document = pdf.Document(title: 'Ressenti · $monthLabel');
  final direction = language == 'ar'
      ? pdf.TextDirection.rtl
      : pdf.TextDirection.ltr;
  final style = pdf.TextStyle(font: font, fontFallback: [?fallback]);
  final accent = PdfColor.fromHex('#006454');
  final entriesWritten = dates.fold<int>(
    0,
    (sum, date) => sum + entries[date]!.length,
  );
  final headers = [t('date'), for (final (_, label) in _fields) t(label)];
  final rows = [
    for (final date in dates)
      [
        date,
        for (final (field, _) in _fields)
          meanValues(
                entries[date]!
                    .map((entry) => entry['data'][field])
                    .whereType<num>(),
              )?.toStringAsFixed(1) ??
              '—',
      ],
  ];
  document.addPage(
    pdf.MultiPage(
      pageFormat: PdfPageFormat.a4,
      textDirection: direction,
      margin: const pdf.EdgeInsets.all(38),
      footer: (context) => pdf.Align(
        alignment: pdf.Alignment.center,
        child: pdf.Text(
          '${context.pageNumber} / ${context.pagesCount}',
          textDirection: pdf.TextDirection.ltr,
          style: style.copyWith(fontSize: 9, color: PdfColors.grey700),
        ),
      ),
      build: (context) => [
        pdf.Text(
          'Ressenti',
          textDirection: pdf.TextDirection.ltr,
          style: style.copyWith(color: accent, fontSize: 32),
        ),
        pdf.Text(
          '${t('monthlyReportHeading')} · $monthLabel',
          style: style.copyWith(fontSize: 18),
        ),
        pdf.SizedBox(height: 10),
        pdf.Text('${t('summaryCount')} · $entriesWritten', style: style),
        pdf.Text(t('reportScope'), style: style),
        pdf.SizedBox(height: 14),
        if (rows.isNotEmpty)
          pdf.TableHelper.fromTextArray(
            headers: direction == pdf.TextDirection.rtl
                ? headers.reversed.toList()
                : headers,
            data: direction == pdf.TextDirection.rtl
                ? rows.map((row) => row.reversed.toList()).toList()
                : rows,
            headerDecoration: pdf.BoxDecoration(color: accent),
            headerStyle: style.copyWith(color: PdfColors.white, fontSize: 9),
            cellStyle: style.copyWith(fontSize: 9),
            headerAlignment: pdf.Alignment.center,
            cellAlignment: pdf.Alignment.center,
            oddRowDecoration: const pdf.BoxDecoration(color: PdfColors.grey100),
            cellPadding: const pdf.EdgeInsets.symmetric(
              vertical: 3,
              horizontal: 3,
            ),
          )
        else
          pdf.Text(t('reviewEmpty'), style: style),
      ],
    ),
  );
  return document.save();
}
