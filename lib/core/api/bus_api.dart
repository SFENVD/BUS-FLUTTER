import 'dart:async';
import 'dart:convert';

import 'package:flutter/foundation.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:http/http.dart' as http;

typedef Json = Map<String, dynamic>;
typedef ApiSession = ({Uri baseUri, String token});

String get initialServerAddress =>
    kIsWeb ? Uri.base.origin : const String.fromEnvironment('API_BASE_URL');

Uri serverUri(String address) {
  final uri = Uri.tryParse(address.trim());
  if (uri == null ||
      !{'http', 'https'}.contains(uri.scheme) ||
      uri.host.isEmpty ||
      uri.hasQuery ||
      uri.hasFragment ||
      uri.userInfo.isNotEmpty ||
      !{'', '/', '/api', '/api/'}.contains(uri.path)) {
    throw const ApiException('请输入服务器地址，例如 https://bus.example.com');
  }
  return uri.replace(path: '/api/');
}

final busApiProvider = Provider<BusApi>((ref) {
  final client = http.Client();
  ref.onDispose(client.close);
  return BusApi(client);
});

class ApiException implements Exception {
  const ApiException(this.message, {this.statusCode});

  final String message;
  final int? statusCode;
}

class ApiResult {
  const ApiResult(this.message);

  final String message;
}

class BusApi {
  BusApi(this._client);

  final http.Client _client;

  Future<Json> request(
    Uri baseUri,
    String path, {
    String? token,
    Json? body,
  }) async {
    final headers = {
      'Accept': 'application/json',
      if (token != null) 'Authorization': 'Bearer $token',
      if (body != null) 'Content-Type': 'application/json',
    };
    final url = baseUri.resolve(path);
    final http.Response response;
    try {
      final pending = body == null
          ? _client.get(url, headers: headers)
          : _client.post(url, headers: headers, body: jsonEncode(body));
      response = await pending.timeout(const Duration(seconds: 55));
    } on TimeoutException {
      throw const ApiException('服务器响应超时，请刷新后查看结果');
    } on http.ClientException {
      throw const ApiException('连接服务器失败，请检查地址和网络');
    }
    Object? data;
    try {
      data = jsonDecode(utf8.decode(response.bodyBytes));
    } on FormatException {
      throw ApiException(
        '服务器返回异常（HTTP ${response.statusCode}）',
        statusCode: response.statusCode,
      );
    }
    if (response.statusCode >= 200 &&
        response.statusCode < 300 &&
        data is Json) {
      return data;
    }
    final detail = data is Json ? data['detail'] : null;
    throw ApiException(
      detail is String ? detail : '请求失败（HTTP ${response.statusCode}）',
      statusCode: response.statusCode,
    );
  }
}

List<T> decodeRows<T>(Json value, String key, T Function(Json) decode) =>
    (value[key] as List? ?? const []).cast<Json>().map(decode).toList();

DateTime decodeTime(Json value, String key) =>
    DateTime.parse(value[key] as String).toLocal();
