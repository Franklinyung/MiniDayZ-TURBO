# MiniDayZ TURBO — Android APK

**MiniDayZ-TURBO-v1.0.apk** — 34 MB，已签名，Android 7.0 (API 24) 及以上。

## 安装

1. 把 APK 传到手机
2. 允许「安装未知来源应用」
3. 安装 → 打开

**横屏启动**，加载约 10-20 秒（首次解压 3100 个资源 + 14MB data.js）。

## 包含内容

与网页版完全一致：
- 枪 37 把全覆盖，无限弹匣（999 发）+ 满耐久
- 弹药生成点已清空（腾给衣物 42% / 工具 15%）
- 出生自带消防斧（满品质）
- 全角色/武器/道具解锁
- 5 倍移动速度
- 载具满油满耐久
- 经验 ×15
- ⚙ 魔改面板（点右上角，18 项开关）

## 签名信息

- Keystore: `minidayz.keystore`（密码 `minidayz2024`，alias `minidayz`）
- 证书: CN=MiniDayZ Turbo, O=Franklinyung
- SHA-256: `0687dee1e52e11337c8a92fb9d58c93c1b0773984bc962dfd89851a458665e43`

自己重新打包时用同一个 keystore 才能覆盖安装。

## 重新打包

```bash
# 依赖：JDK 17、Android SDK (platform 34 + build-tools 34.0.0)、Gradle 8.7、Cordova 13
export JAVA_HOME=/usr/lib/jvm/java-17-openjdk-amd64
export ANDROID_SDK_ROOT=/home/ykl/android-sdk

cd /home/ykl/minidayz-apk
cordova build android --release -- \
  --packageType=apk \
  --keystore=minidayz.keystore \
  --storePassword=minidayz2024 \
  --alias=minidayz \
  --password=minidayz2024
```

产物：`platforms/android/app/build/outputs/apk/release/app-release.apk`

## 打包踩过的坑

1. **`BackgroundColor` 必须写 `#ff000000` 而不是 `0xff000000`**
   Cordova 会把它直接塞进 `res/values/colors.xml`，缺 `#` 会让 aapt2 报
   `Invalid <color>`。

2. **Kotlin stdlib 版本冲突**
   cordova-android 13 会同时拉 kotlin-stdlib 1.8.22 和 1.6.21，报 Duplicate class。
   在 `platforms/android/app/build.gradle` 加：
   ```gradle
   configurations.all {
       resolutionStrategy {
           force "org.jetbrains.kotlin:kotlin-stdlib:1.9.24"
           force "org.jetbrains.kotlin:kotlin-stdlib-jdk8:1.9.24"
       }
   }
   ```

3. **Cordova 13 默认输出 AAB 不是 APK**
   加 `--packageType=apk`。

4. **sdkmanager 需要 Java 17**
   系统的 Java 11 会报 UnsupportedClassVersionError。

## 已知限制

- Service Worker 在 WebView 里用 `https://localhost` scheme，缓存行为和浏览器略有差异。
  如果启动后画面异常，卸载重装一次（会重建缓存）。
- APK 内资源是打包时的快照，改了 `www/` 之后必须重新 build 才会生效。
