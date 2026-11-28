import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../core/api/bus_api.dart';
import '../../core/api/workspace_provider.dart';
import '../../core/providers/auth_provider.dart';

class WorkspaceGate extends ConsumerWidget {
  const WorkspaceGate({required this.child, super.key});

  final Widget child;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final workspace = ref.watch(workspaceProvider);
    if (workspace.value?['user'] != null) {
      return child;
    }
    final error = workspace.error;
    return Scaffold(
      body: Center(
        child: error == null
            ? const CircularProgressIndicator()
            : Column(
                mainAxisSize: MainAxisSize.min,
                children: [
                  Text(error is ApiException ? error.message : '读取业务数据失败'),
                  FilledButton(
                    onPressed: ref.read(workspaceProvider.notifier).refresh,
                    child: const Text('重试'),
                  ),
                  TextButton(
                    onPressed: ref.read(authControllerProvider.notifier).logout,
                    child: const Text('返回登录'),
                  ),
                ],
              ),
      ),
    );
  }
}
