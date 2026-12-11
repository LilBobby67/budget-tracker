import 'package:flet/flet.dart';
import 'package:flutter/services.dart';

/// Runs Python's calls on the Android side, which opens the system installer.
class ApkInstallerService extends FletService {
  ApkInstallerService({required super.control});

  static const MethodChannel _channel = MethodChannel('dev.flet.apk_install');

  @override
  void init() {
    super.init();
    control.addInvokeMethodListener(invokeMethod);
  }

  @override
  void dispose() {
    control.removeInvokeMethodListener(invokeMethod);
    super.dispose();
  }

  Future<dynamic> invokeMethod(String name, [dynamic args]) async {
    switch (name) {
      case "can_install":
        return await _channel.invokeMethod<bool>('canInstall') ?? false;
      case "allow_settings":
        await _channel.invokeMethod<void>('allowSettings');
        return null;
      case "install":
        return await _channel.invokeMethod<bool>('install', {'path': args['path']}) ?? false;
      default:
        throw Exception("Unknown ApkInstaller method: $name");
    }
  }
}
