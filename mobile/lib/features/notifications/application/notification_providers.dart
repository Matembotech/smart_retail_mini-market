import 'dart:async';

import 'package:flutter/foundation.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../auth/application/auth_providers.dart';
import '../data/notification_models.dart';
import '../data/notification_repository.dart';

final notificationRepositoryProvider = Provider<NotificationRepository>(
  (ref) => NotificationRepository(ref.watch(apiClientProvider)),
);

@immutable
class NotificationState {
  const NotificationState({
    this.items = const <AppNotification>[],
    this.unreadCount = 0,
    this.isLoading = false,
    this.errorMessage,
  });

  final List<AppNotification> items;
  final int unreadCount;
  final bool isLoading;
  final String? errorMessage;

  NotificationState copyWith({
    List<AppNotification>? items,
    int? unreadCount,
    bool? isLoading,
    String? errorMessage,
    bool clearError = false,
  }) {
    return NotificationState(
      items: items ?? this.items,
      unreadCount: unreadCount ?? this.unreadCount,
      isLoading: isLoading ?? this.isLoading,
      errorMessage: clearError ? null : (errorMessage ?? this.errorMessage),
    );
  }
}

class NotificationController extends Notifier<NotificationState> {
  static const Duration _autoRefreshCooldown = Duration(seconds: 20);
  static const Duration _pollInterval = Duration(seconds: 60);

  DateTime? _lastFetch;
  bool _inFlight = false;
  String? _activeUserId;
  Timer? _pollTimer;

  @override
  NotificationState build() {
    ref.onDispose(() {
      _pollTimer?.cancel();
      _pollTimer = null;
    });

    final session = ref.watch(authControllerProvider).value;
    if (session == null) {
      _activeUserId = null;
      _lastFetch = null;
      _inFlight = false;
      _stopPolling();
      return const NotificationState();
    }

    if (_activeUserId != session.user.id) {
      _activeUserId = session.user.id;
      _lastFetch = null;
      _stopPolling();
      // Defer refresh to avoid reading providers during build (they aren't
      // initialized yet). The polling timer also handles periodic reloads.
      Future.microtask(() => unawaited(refresh(force: true)));
    }

    _startPolling();
    return const NotificationState();
  }

  void _startPolling() {
    _stopPolling();
    _pollTimer = Timer.periodic(_pollInterval, (_) {
      unawaited(refresh(force: false));
    });
  }

  void _stopPolling() {
    _pollTimer?.cancel();
    _pollTimer = null;
  }

  Future<void> refresh({bool force = false}) async {
    final session = ref.read(authControllerProvider).value;
    if (session == null || _inFlight) return;
    final userId = session.user.id;
    final now = DateTime.now().toUtc();
    if (!force &&
        _lastFetch != null &&
        now.difference(_lastFetch!) < _autoRefreshCooldown) {
      return;
    }

    _inFlight = true;
    _lastFetch = now;
    state = state.copyWith(isLoading: true, clearError: true);
    try {
      final result = await ref.read(notificationRepositoryProvider).list();
      if (_activeUserId != userId) return;
      state = NotificationState(
        items: result.items,
        unreadCount: result.unreadCount,
        isLoading: false,
      );
    } catch (error) {
      if (_activeUserId != userId) return;
      state = state.copyWith(isLoading: false, errorMessage: error.toString());
    } finally {
      _inFlight = false;
    }
  }

  Future<void> markAsRead(AppNotification notification) async {
    if (!notification.isUnread) return;
    try {
      final updated = await ref
          .read(notificationRepositoryProvider)
          .markAsRead(notification.id);
      final nextItems = state.items
          .map((item) => item.id == updated.id ? updated : item)
          .toList(growable: false);
      final nextUnread = nextItems.where((item) => item.isUnread).length;
      state = state.copyWith(items: nextItems, unreadCount: nextUnread);
    } catch (_) {
      // Keep current state if the network call fails.
    }
  }

  Future<void> markAllAsRead() async {
    if (state.unreadCount == 0) return;
    try {
      await ref.read(notificationRepositoryProvider).markAllAsRead();
      final now = DateTime.now().toUtc();
      final nextItems = state.items
          .map((item) => item.isUnread ? item.copyWith(readAt: now) : item)
          .toList(growable: false);
      state = state.copyWith(items: nextItems, unreadCount: 0);
    } catch (_) {
      // Keep current state if the network call fails.
    }
  }
}

final notificationControllerProvider =
    NotifierProvider<NotificationController, NotificationState>(
      NotificationController.new,
    );
