typedef RunAction = Future<bool> Function(
  Future<void> Function() action, {
  String? success,
});
