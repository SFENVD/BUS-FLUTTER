import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../api/bus_api.dart';
import '../models/app_mode.dart';
import '../models/user_model.dart';
import 'app_mode_provider.dart';

final authControllerProvider = NotifierProvider<AuthController, AuthState>(
  AuthController.new,
);

class AuthState {
  const AuthState({
    required this.serverAddress,
    this.user,
    this.session,
    this.isLoading = false,
    this.errorMessage,
  });

  final String serverAddress;
  final UserModel? user;
  final ApiSession? session;
  final bool isLoading;
  final String? errorMessage;

  bool get isAuthenticated => user != null && session != null;
}

class AuthController extends Notifier<AuthState> {
  int _attempt = 0;

  @override
  AuthState build() => AuthState(serverAddress: initialServerAddress);

  Future<void> login({
    required String phone,
    required String password,
    required AppMode mode,
    required String serverAddress,
  }) async {
    final attempt = ++_attempt;
    state = AuthState(serverAddress: serverAddress, isLoading: true);
    try {
      final baseUri = serverUri(serverAddress);
      final reply = await ref
          .read(busApiProvider)
          .request(
            baseUri,
            'login',
            body: {
              'phone': phone.trim(),
              'password': password,
              'role': mode.value,
            },
          );
      if (!_canFinish(attempt, mode)) {
        return;
      }
      state = AuthState(
        serverAddress: serverAddress,
        user: UserModel.fromJson(reply['user'] as Json),
        session: (baseUri: baseUri, token: reply['token'] as String),
      );
    } catch (error) {
      if (_canFinish(attempt, mode)) {
        state = AuthState(
          serverAddress: serverAddress,
          errorMessage: error is ApiException ? error.message : '登录响应格式错误',
        );
      }
    }
  }

  bool _canFinish(int attempt, AppMode mode) =>
      ref.mounted &&
      attempt == _attempt &&
      ref.read(appModeControllerProvider) == mode;

  void logout() {
    _attempt++;
    state = AuthState(serverAddress: state.serverAddress);
  }
}
