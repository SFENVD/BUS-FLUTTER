import 'dart:async';

import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../models/user_model.dart';
import '../providers/auth_provider.dart';
import 'bus_api.dart';

final workspaceProvider =
    NotifierProvider<WorkspaceController, AsyncValue<Json>>(
      WorkspaceController.new,
    );

final workspaceUserProvider = Provider<UserModel?>((ref) {
  final user = ref.watch(workspaceProvider).value?['user'];
  return user is Json ? UserModel.fromJson(user) : null;
});

class WorkspaceController extends Notifier<AsyncValue<Json>> {
  int _nextRequest = 0;
  int _latestApplied = 0;

  @override
  AsyncValue<Json> build() {
    final session = ref.watch(authControllerProvider.select((s) => s.session));
    if (session == null) {
      return const AsyncData({});
    }
    unawaited(Future.microtask(() => _refresh(session)));
    final timer = Timer.periodic(
      const Duration(seconds: 5),
      (_) => unawaited(_refresh(session)),
    );
    ref.onDispose(timer.cancel);
    return const AsyncLoading();
  }

  bool _isCurrent(ApiSession session) =>
      ref.mounted && ref.read(authControllerProvider).session == session;

  Future<void> refresh() async {
    final session = ref.read(authControllerProvider).session;
    if (session != null) {
      await _refresh(session);
    }
  }

  Future<void> _refresh(ApiSession session) async {
    if (!_isCurrent(session)) {
      return;
    }
    final request = ++_nextRequest;
    try {
      final data = await ref
          .read(busApiProvider)
          .request(session.baseUri, 'workspace', token: session.token);
      if (_isCurrent(session) && request > _latestApplied) {
        _latestApplied = request;
        state = AsyncData(data);
      }
    } on ApiException catch (error, stack) {
      if (!_isCurrent(session) || request < _latestApplied) {
        return;
      }
      if (error.statusCode == 401) {
        ref.read(authControllerProvider.notifier).logout();
      } else if (!state.hasValue) {
        state = AsyncError(error, stack);
      }
    }
  }

  Future<ApiResult> perform(String action, [Json body = const {}]) async {
    final session = ref.read(authControllerProvider).session;
    if (session == null) {
      return const ApiResult('请重新登录');
    }
    try {
      final reply = await ref
          .read(busApiProvider)
          .request(
            session.baseUri,
            'actions/$action',
            token: session.token,
            body: body,
          );
      await _refresh(session);
      return ApiResult(reply['message'] as String);
    } on ApiException catch (error) {
      if (_isCurrent(session)) {
        if (error.statusCode == 401) {
          ref.read(authControllerProvider.notifier).logout();
        } else if (error.statusCode == 409) {
          unawaited(_refresh(session));
        }
      }
      return ApiResult(error.message);
    }
  }
}
