package dev.ticky.apk;

import android.content.Context;
import android.content.Intent;
import android.net.Uri;
import android.os.Build;
import android.provider.Settings;

import androidx.annotation.NonNull;
import androidx.core.content.FileProvider;

import java.io.File;

import io.flutter.embedding.engine.plugins.FlutterPlugin;
import io.flutter.plugin.common.MethodCall;
import io.flutter.plugin.common.MethodChannel;

/** Opens Android's installer for an APK in the app's own cache or files folder. */
public class ApkPlugin implements FlutterPlugin, MethodChannel.MethodCallHandler {
    private MethodChannel channel;
    private Context context;

    @Override
    public void onAttachedToEngine(@NonNull FlutterPluginBinding binding) {
        context = binding.getApplicationContext();
        channel = new MethodChannel(binding.getBinaryMessenger(), "dev.flet.apk_install");
        channel.setMethodCallHandler(this);
    }

    @Override
    public void onDetachedFromEngine(@NonNull FlutterPluginBinding binding) {
        channel.setMethodCallHandler(null);
        channel = null;
        context = null;
    }

    @Override
    public void onMethodCall(@NonNull MethodCall call, @NonNull MethodChannel.Result result) {
        try {
            switch (call.method) {
                case "canInstall":
                    result.success(Build.VERSION.SDK_INT < 26
                            || context.getPackageManager().canRequestPackageInstalls());
                    break;
                case "allowSettings": {
                    Intent settings = new Intent(Settings.ACTION_MANAGE_UNKNOWN_APP_SOURCES,
                            Uri.parse("package:" + context.getPackageName()));
                    settings.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
                    context.startActivity(settings);
                    result.success(null);
                    break;
                }
                case "install": {
                    String path = call.argument("path");
                    File file = path == null ? null : new File(path);
                    if (file == null || !file.isFile()) {
                        result.error("missing", "The APK file was not found", null);
                        break;
                    }
                    Uri uri = FileProvider.getUriForFile(
                            context, context.getPackageName() + ".flet_apk_install", file);
                    Intent install = new Intent(Intent.ACTION_VIEW);
                    install.setDataAndType(uri, "application/vnd.android.package-archive");
                    install.addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION | Intent.FLAG_ACTIVITY_NEW_TASK);
                    context.startActivity(install);
                    result.success(true);
                    break;
                }
                default:
                    result.notImplemented();
            }
        } catch (Exception e) {
            result.error("failed", e.getMessage(), null);
        }
    }
}
