import 'package:dio/dio.dart';
import 'package:flutter/foundation.dart';

class ApiFailure implements Exception {
  final String code;
  const ApiFailure(this.code);
  @override
  String toString() => code;
}

class JournalApi {
  final Dio dio;
  String? token;
  JournalApi({Dio? client}) : dio = client ?? Dio() {
    const endpoint = String.fromEnvironment(
      'API_BASE_URL',
      defaultValue: 'http://10.0.2.2:8000',
    );
    final uri = Uri.parse(endpoint);
    final local = {'localhost', '127.0.0.1', '10.0.2.2'}.contains(uri.host);
    if (uri.scheme != 'https' &&
        !(kDebugMode && local && uri.scheme == 'http')) {
      throw const ApiFailure('https_required');
    }
    dio.options = BaseOptions(
      baseUrl: endpoint,
      connectTimeout: const Duration(seconds: 10),
      receiveTimeout: const Duration(seconds: 90),
      sendTimeout: const Duration(seconds: 20),
    );
    // No request/response logger: payloads contain private journal text.
  }
  Future<Map<String, dynamic>> request(
    String method,
    String path, [
    Map<String, dynamic>? body,
  ]) async {
    try {
      final response = await dio.request(
        path,
        data: body,
        options: Options(
          method: method,
          headers: {if (token != null) 'Authorization': 'Bearer $token'},
        ),
      );
      return response.data == null || response.data == ''
          ? {}
          : Map<String, dynamic>.from(response.data);
    } on DioException catch (error) {
      final data = error.response?.data;
      final detail = data is Map ? data['detail'] : null;
      throw ApiFailure(
        detail is Map
            ? '${detail['code']}'
            : error.response?.statusCode == 401
            ? 'unauthorized'
            : 'connection_failed',
      );
    }
  }
}
