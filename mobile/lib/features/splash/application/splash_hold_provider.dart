import 'dart:async';

import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../core/design/app_spacing.dart';

/// Keeps the branded splash visible for [AppDurations.splashHold] on cold start.
///
/// Session restore is usually instant, which would make the splash flash for a
/// frame or two. This gate lets the router hold `/` until the brand screen has
/// been seen (or the user taps it), then release it into the auth redirect.
final splashHoldProvider = NotifierProvider<SplashHold, bool>(SplashHold.new);

class SplashHold extends Notifier<bool> {
  Timer? _timer;

  @override
  bool build() {
    _timer = Timer(AppDurations.splashHold, release);
    ref.onDispose(() {
      _timer?.cancel();
      _timer = null;
    });
    return false;
  }

  /// Ends the hold immediately, e.g. when the splash is tapped.
  void release() {
    _timer?.cancel();
    _timer = null;
    if (!state) state = true;
  }
}
