import 'package:flutter_local_notifications/flutter_local_notifications.dart';
import 'package:flutter_timezone/flutter_timezone.dart';
import 'package:material_ui/material_ui.dart';
import 'package:timezone/data/latest_all.dart' as zones;
import 'package:timezone/timezone.dart' as tz;

import 'store.dart';
import 'words.dart';

class DailyReminder {
  static const storageKey = 'daily_reminder_minutes';
  static const id = 120;
  final plugin = FlutterLocalNotificationsPlugin();
  Future<void>? _initialized;

  Future<void> _initialize() async {
    zones.initializeTimeZones();
    await plugin.initialize(
      settings: const InitializationSettings(
        android: AndroidInitializationSettings('ic_notification'),
        iOS: DarwinInitializationSettings(
          requestAlertPermission: false,
          requestBadgePermission: false,
          requestSoundPermission: false,
        ),
      ),
    );
  }

  Future<bool> schedule(TimeOfDay time, String language) async {
    await (_initialized ??= _initialize());
    final android = plugin
        .resolvePlatformSpecificImplementation<
          AndroidFlutterLocalNotificationsPlugin
        >();
    final ios = plugin
        .resolvePlatformSpecificImplementation<
          IOSFlutterLocalNotificationsPlugin
        >();
    final allowed =
        await android?.requestNotificationsPermission() ??
        await ios?.requestPermissions(alert: true, sound: true) ??
        false;
    if (!allowed) return false;
    final info = await FlutterTimezone.getLocalTimezone();
    final location = tz.getLocation(info.identifier);
    final now = tz.TZDateTime.now(location);
    var next = tz.TZDateTime(
      location,
      now.year,
      now.month,
      now.day,
      time.hour,
      time.minute,
    );
    if (!next.isAfter(now)) {
      next = tz.TZDateTime(
        location,
        now.year,
        now.month,
        now.day + 1,
        time.hour,
        time.minute,
      );
    }
    await plugin.zonedSchedule(
      id: id,
      title: 'Ressenti',
      body: tr(language, 'reminderBody'),
      scheduledDate: next,
      notificationDetails: const NotificationDetails(
        android: AndroidNotificationDetails('journal_reminder', 'Ressenti'),
        iOS: DarwinNotificationDetails(),
      ),
      androidScheduleMode: AndroidScheduleMode.inexactAllowWhileIdle,
      matchDateTimeComponents: DateTimeComponents.time,
    );
    return true;
  }

  Future<void> clear(KeyVault vault) async {
    if (await vault.read(storageKey) == null) return;
    await (_initialized ??= _initialize());
    await plugin.cancel(id: id);
    await vault.remove(storageKey);
  }
}

final dailyReminder = DailyReminder();
