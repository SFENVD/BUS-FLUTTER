import 'package:flutter/foundation.dart';
import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../core/models/app_mode.dart';
import '../../../core/providers/app_mode_provider.dart';
import '../../../core/providers/auth_provider.dart';
import '../../../shared/widgets/app_mode_switcher.dart';

class LoginPage extends ConsumerStatefulWidget {
  const LoginPage({super.key});

  @override
  ConsumerState<LoginPage> createState() => _LoginPageState();
}

class _LoginPageState extends ConsumerState<LoginPage> {
  final _form = GlobalKey<FormState>();
  final _phone = TextEditingController();
  final _password = TextEditingController();
  late final TextEditingController _server;

  @override
  void initState() {
    super.initState();
    _server = TextEditingController(
      text: ref.read(authControllerProvider).serverAddress,
    );
  }

  @override
  void dispose() {
    _server.dispose();
    _phone.dispose();
    _password.dispose();
    super.dispose();
  }

  Future<void> _submit(AppMode mode) async {
    if (!_form.currentState!.validate()) {
      return;
    }
    await ref
        .read(authControllerProvider.notifier)
        .login(
          phone: _phone.text,
          password: _password.text,
          mode: mode,
          serverAddress: _server.text.trim(),
        );
  }

  String? _required(String? value) =>
      value == null || value.trim().isEmpty ? '请填写此项' : null;

  @override
  Widget build(BuildContext context) {
    final mode = ref.watch(appModeControllerProvider);
    final auth = ref.watch(authControllerProvider);
    final theme = Theme.of(context);
    return Scaffold(
      body: SafeArea(
        child: Center(
          child: SingleChildScrollView(
            padding: const EdgeInsets.all(20),
            child: ConstrainedBox(
              constraints: const BoxConstraints(maxWidth: 480),
              child: Card(
                child: Padding(
                  padding: const EdgeInsets.all(24),
                  child: Form(
                    key: _form,
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.stretch,
                      children: [
                        Text('校车管理系统', style: theme.textTheme.headlineMedium),
                        const SizedBox(height: 16),
                        const AppModeSwitcher(),
                        const SizedBox(height: 20),
                        if (!kIsWeb) ...[
                          TextFormField(
                            controller: _server,
                            keyboardType: TextInputType.url,
                            enabled: !auth.isLoading,
                            decoration: const InputDecoration(
                              labelText: '服务器地址',
                              hintText: 'https://bus.example.com',
                            ),
                            validator: _required,
                          ),
                          const SizedBox(height: 12),
                        ],
                        TextFormField(
                          controller: _phone,
                          enabled: !auth.isLoading,
                          keyboardType: TextInputType.phone,
                          inputFormatters: [
                            FilteringTextInputFormatter.digitsOnly,
                          ],
                          decoration: const InputDecoration(labelText: '手机号'),
                          validator: _required,
                        ),
                        const SizedBox(height: 12),
                        TextFormField(
                          controller: _password,
                          enabled: !auth.isLoading,
                          obscureText: true,
                          textInputAction: TextInputAction.done,
                          onFieldSubmitted: (_) => _submit(mode),
                          decoration: const InputDecoration(labelText: '密码'),
                          validator: _required,
                        ),
                        if (auth.errorMessage case final message?) ...[
                          const SizedBox(height: 10),
                          Text(
                            message,
                            style: TextStyle(color: theme.colorScheme.error),
                          ),
                        ],
                        const SizedBox(height: 18),
                        FilledButton(
                          onPressed: auth.isLoading
                              ? null
                              : () => _submit(mode),
                          child: Text(auth.isLoading ? '登录中…' : '登录'),
                        ),
                        TextButton(
                          onPressed: auth.isLoading
                              ? null
                              : () {
                                  _phone.text = switch (mode) {
                                    AppMode.passenger => '13800000001',
                                    AppMode.driver => '13800000002',
                                    AppMode.admin => '13800000003',
                                  };
                                  _password.text = '123456';
                                },
                          child: const Text('填入当前角色的示例账号'),
                        ),
                      ],
                    ),
                  ),
                ),
              ),
            ),
          ),
        ),
      ),
    );
  }
}
