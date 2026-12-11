package dev.ticky.apk;

import androidx.core.content.FileProvider;

/** Its own class, so it does not collide with the file provider the Flet app template declares. */
public class ApkFileProvider extends FileProvider {}
