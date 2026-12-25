import 'package:connectivity_plus/connectivity_plus.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

enum NetworkStatus { online, offline }

abstract interface class ConnectivityService {
  Future<NetworkStatus> check();
  Stream<NetworkStatus> get onStatusChanged;
}

class ConnectivityPlusService implements ConnectivityService {
  ConnectivityPlusService([Connectivity? connectivity])
    : _connectivity = connectivity ?? Connectivity();

  final Connectivity _connectivity;

  @override
  Future<NetworkStatus> check() async =>
      _mapResults(await _connectivity.checkConnectivity());

  @override
  Stream<NetworkStatus> get onStatusChanged =>
      _connectivity.onConnectivityChanged.map(_mapResults).distinct();

  static NetworkStatus _mapResults(List<ConnectivityResult> results) {
    return results.any((result) => result != ConnectivityResult.none)
        ? NetworkStatus.online
        : NetworkStatus.offline;
  }
}

final connectivityServiceProvider = Provider<ConnectivityService>(
  (ref) => ConnectivityPlusService(),
);

final networkStatusProvider = StreamProvider<NetworkStatus>(
  (ref) => ref.watch(connectivityServiceProvider).onStatusChanged,
);
