package kr.zin3377.snsboost;

import android.Manifest;
import android.annotation.SuppressLint;
import android.app.Activity;
import android.app.DownloadManager;
import android.content.ClipData;
import android.content.ContentValues;
import android.content.Intent;
import android.content.pm.PackageManager;
import android.net.Uri;
import android.os.Build;
import android.os.Bundle;
import android.os.Environment;
import android.provider.MediaStore;
import android.util.Base64;
import android.util.Log;
import android.view.ViewGroup;
import android.webkit.CookieManager;
import android.webkit.JavascriptInterface;
import android.webkit.MimeTypeMap;
import android.webkit.ValueCallback;
import android.webkit.WebChromeClient;
import android.webkit.WebResourceError;
import android.webkit.WebResourceRequest;
import android.webkit.WebResourceResponse;
import android.webkit.WebSettings;
import android.webkit.WebView;
import android.webkit.WebViewClient;
import android.widget.FrameLayout;
import android.widget.Toast;

import androidx.activity.ComponentActivity;
import androidx.activity.OnBackPressedCallback;
import androidx.activity.result.ActivityResultLauncher;
import androidx.activity.result.contract.ActivityResultContracts;
import androidx.core.content.FileProvider;
import androidx.webkit.WebViewAssetLoader;

import java.io.File;
import java.io.FileOutputStream;
import java.io.OutputStream;
import java.text.SimpleDateFormat;
import java.util.ArrayList;
import java.util.Date;
import java.util.Locale;

/**
 * SNS부스트 v3.0 — 안드로이드 앱 껍데기.
 *
 * · https://zin3377.github.io/sns-boost-app/ 를 WebView로 엽니다.
 * · 인터넷이 끊기면 앱에 함께 넣어둔 화면(assets/www)으로 자동 전환해 계속 쓸 수 있습니다.
 * · 사진·동영상 첨부(<input type="file">)와 카드 이미지 저장(다운로드)을 지원합니다.
 */
public class MainActivity extends ComponentActivity {

    private static final String TAG = "SNSBoost";
    private static final String REMOTE_URL = "https://zin3377.github.io/sns-boost-app/";
    private static final String ASSET_HOST = "appassets.androidplatform.net";
    private static final String LOCAL_URL = "https://" + ASSET_HOST + "/assets/www/index.html";
    private static final String FILE_PROVIDER_AUTHORITY = "kr.zin3377.snsboost.fileprovider";
    private static final int REQ_WRITE_STORAGE = 1001;

    private WebView webView;
    private WebViewAssetLoader assetLoader;
    private ValueCallback<Uri[]> pendingFileCallback;
    private ActivityResultLauncher<Intent> fileChooserLauncher;
    private Uri cameraOutputUri;
    private boolean usingLocalFallback = false;
    private byte[] pendingLegacyBytes;
    private String pendingLegacyName;
    private String pendingLegacyMime;

    @SuppressLint("SetJavaScriptEnabled")
    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);

        assetLoader = new WebViewAssetLoader.Builder()
                .setDomain(ASSET_HOST)
                .addPathHandler("/assets/", new WebViewAssetLoader.AssetsPathHandler(this))
                .build();

        fileChooserLauncher = registerForActivityResult(
                new ActivityResultContracts.StartActivityForResult(),
                result -> {
                    ValueCallback<Uri[]> callback = pendingFileCallback;
                    pendingFileCallback = null;
                    Uri[] uris = null;
                    if (result.getResultCode() == Activity.RESULT_OK) {
                        Intent data = result.getData();
                        if (data != null) {
                            ClipData clip = data.getClipData();
                            if (clip != null && clip.getItemCount() > 0) {
                                uris = new Uri[clip.getItemCount()];
                                for (int i = 0; i < clip.getItemCount(); i++) {
                                    uris[i] = clip.getItemAt(i).getUri();
                                }
                            } else if (data.getData() != null) {
                                uris = new Uri[]{data.getData()};
                            }
                        }
                        // 카메라 촬영은 결과 데이터 없이 EXTRA_OUTPUT 파일로 돌아옵니다.
                        if (uris == null && cameraOutputUri != null) {
                            uris = new Uri[]{cameraOutputUri};
                        }
                    }
                    cameraOutputUri = null;
                    if (callback != null) callback.onReceiveValue(uris);
                });

        FrameLayout root = new FrameLayout(this);
        root.setLayoutParams(new FrameLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.MATCH_PARENT));
        root.setBackgroundColor(0xFFFBF4E6);

        webView = new WebView(this);
        webView.setLayoutParams(new FrameLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.MATCH_PARENT));
        webView.setBackgroundColor(0xFFFBF4E6);
        root.addView(webView);
        setContentView(root);

        configureWebView();

        if (savedInstanceState != null) {
            webView.restoreState(savedInstanceState);
        }
        if (webView.getUrl() == null) {
            webView.loadUrl(REMOTE_URL);
        }

        getOnBackPressedDispatcher().addCallback(this, new OnBackPressedCallback(true) {
            @Override
            public void handleOnBackPressed() {
                if (webView != null && webView.canGoBack()) {
                    webView.goBack();
                } else {
                    setEnabled(false);
                    getOnBackPressedDispatcher().onBackPressed();
                }
            }
        });
    }

    @SuppressLint("SetJavaScriptEnabled")
    private void configureWebView() {
        WebSettings s = webView.getSettings();
        s.setJavaScriptEnabled(true);
        s.setDomStorageEnabled(true);
        s.setDatabaseEnabled(true);
        s.setMediaPlaybackRequiresUserGesture(false);
        s.setAllowFileAccess(false);
        s.setAllowContentAccess(true);
        s.setMixedContentMode(WebSettings.MIXED_CONTENT_NEVER_ALLOW);
        s.setSupportMultipleWindows(false);
        s.setJavaScriptCanOpenWindowsAutomatically(false);
        s.setUseWideViewPort(true);
        s.setLoadWithOverviewMode(false);
        s.setBuiltInZoomControls(false);
        s.setDisplayZoomControls(false);
        s.setTextZoom(100);
        s.setCacheMode(WebSettings.LOAD_DEFAULT);
        s.setUserAgentString(s.getUserAgentString() + " SNSBoostApp/3.0");

        CookieManager cookies = CookieManager.getInstance();
        cookies.setAcceptCookie(true);
        cookies.setAcceptThirdPartyCookies(webView, false);

        webView.addJavascriptInterface(new AppBridge(), "SNSBoostApp");
        webView.setWebViewClient(new AppWebViewClient());
        webView.setWebChromeClient(new AppChromeClient());
        webView.setDownloadListener((url, userAgent, contentDisposition, mimeType, contentLength) ->
                handleDownload(url, userAgent, contentDisposition, mimeType));
    }

    /* ------------------------------------------------------------ 페이지 */

    private class AppWebViewClient extends WebViewClient {

        @Override
        public WebResourceResponse shouldInterceptRequest(WebView view, WebResourceRequest request) {
            return assetLoader.shouldInterceptRequest(request.getUrl());
        }

        @Override
        public boolean shouldOverrideUrlLoading(WebView view, WebResourceRequest request) {
            Uri uri = request.getUrl();
            String scheme = uri.getScheme() == null ? "" : uri.getScheme().toLowerCase(Locale.ROOT);
            String host = uri.getHost() == null ? "" : uri.getHost().toLowerCase(Locale.ROOT);

            boolean inApp = "https".equals(scheme)
                    && ("zin3377.github.io".equals(host) || ASSET_HOST.equals(host));
            if (inApp) return false;

            if ("http".equals(scheme) || "https".equals(scheme)
                    || "mailto".equals(scheme) || "tel".equals(scheme) || "sms".equals(scheme)) {
                try {
                    startActivity(new Intent(Intent.ACTION_VIEW, uri));
                } catch (Exception e) {
                    toast("이 링크를 열 수 있는 앱이 없어요");
                }
                return true;
            }
            // 그 밖의 스킴(intent:, market:, kakaotalk: 등)은 설치된 앱으로 넘깁니다.
            try {
                startActivity(new Intent(Intent.ACTION_VIEW, uri));
            } catch (Exception ignored) {
            }
            return true;
        }

        @Override
        public void onReceivedError(WebView view, WebResourceRequest request, WebResourceError error) {
            if (request != null && request.isForMainFrame()) {
                Log.w(TAG, "main frame error: " + (error == null ? "?" : error.getDescription()));
                goOffline();
            }
        }

        @Override
        public void onReceivedHttpError(WebView view, WebResourceRequest request, WebResourceResponse response) {
            // 화면 자체는 404·5xx에서도 대체로 뜨므로 손대지 않습니다.
        }
    }

    private void goOffline() {
        runOnUiThread(() -> {
            if (usingLocalFallback) {
                // 앱에 넣어둔 화면조차 열리지 않으면 더 시도하지 않습니다.
                toast("인터넷에 연결되지 않았어요. 연결 후 다시 열어 주세요");
                return;
            }
            usingLocalFallback = true;
            toast("오프라인 화면으로 열었어요");
            webView.loadUrl(LOCAL_URL);
        });
    }

    /* --------------------------------------------------- 사진·영상 첨부 */

    private class AppChromeClient extends WebChromeClient {

        @Override
        public boolean onShowFileChooser(WebView view, ValueCallback<Uri[]> callback,
                                         FileChooserParams params) {
            if (pendingFileCallback != null) {
                pendingFileCallback.onReceiveValue(null);
                pendingFileCallback = null;
            }
            pendingFileCallback = callback;

            Intent content = new Intent(Intent.ACTION_GET_CONTENT);
            content.addCategory(Intent.CATEGORY_OPENABLE);
            content.setType("*/*");
            String[] accept = params == null ? null : params.getAcceptTypes();
            if (accept != null && accept.length > 0) {
                ArrayList<String> types = new ArrayList<>();
                for (String raw : accept) {
                    if (raw == null) continue;
                    for (String t : raw.split(",")) {
                        String trimmed = t.trim();
                        if (!trimmed.isEmpty()) types.add(trimmed);
                    }
                }
                if (!types.isEmpty()) {
                    content.putExtra(Intent.EXTRA_MIME_TYPES, types.toArray(new String[0]));
                }
            }
            boolean multiple = params != null
                    && params.getMode() == FileChooserParams.MODE_OPEN_MULTIPLE;
            if (multiple) {
                content.putExtra(Intent.EXTRA_ALLOW_MULTIPLE, true);
            }

            Intent chooser = Intent.createChooser(content, "사진·영상 선택");
            Intent camera = buildCameraIntent();
            if (camera != null) {
                chooser.putExtra(Intent.EXTRA_INITIAL_INTENTS, new Intent[]{camera});
            }

            try {
                fileChooserLauncher.launch(chooser);
            } catch (Exception e) {
                Log.w(TAG, "file chooser failed", e);
                pendingFileCallback = null;
                if (callback != null) callback.onReceiveValue(null);
                return false;
            }
            return true;
        }

        @Override
        public void onPermissionRequest(final android.webkit.PermissionRequest request) {
            // 카메라·마이크 등 웹 권한 요청은 이 앱에서 쓰지 않습니다.
            request.deny();
        }
    }

    private Intent buildCameraIntent() {
        try {
            File dir = new File(getCacheDir(), "camera");
            if (!dir.exists() && !dir.mkdirs()) return null;
            String name = "snsboost_" + new SimpleDateFormat("yyyyMMdd_HHmmss", Locale.KOREA)
                    .format(new Date()) + ".jpg";
            File out = new File(dir, name);
            cameraOutputUri = FileProvider.getUriForFile(this, FILE_PROVIDER_AUTHORITY, out);
            Intent intent = new Intent(MediaStore.ACTION_IMAGE_CAPTURE);
            intent.putExtra(MediaStore.EXTRA_OUTPUT, cameraOutputUri);
            intent.addFlags(Intent.FLAG_GRANT_WRITE_URI_PERMISSION | Intent.FLAG_GRANT_READ_URI_PERMISSION);
            if (intent.resolveActivity(getPackageManager()) == null) {
                cameraOutputUri = null;
                return null;
            }
            return intent;
        } catch (Exception e) {
            cameraOutputUri = null;
            return null;
        }
    }

    /* -------------------------------------------------------- 저장(다운로드) */

    private void handleDownload(String url, String userAgent, String contentDisposition, String mimeType) {
        if (url == null) return;
        if (url.startsWith("data:")) {
            saveDataUrl(url, mimeType);
        } else if (url.startsWith("blob:")) {
            saveBlobUrl(url, mimeType);
        } else if (url.startsWith("http://") || url.startsWith("https://")) {
            enqueueHttpDownload(url, userAgent, contentDisposition, mimeType);
        } else {
            try {
                startActivity(new Intent(Intent.ACTION_VIEW, Uri.parse(url)));
            } catch (Exception e) {
                toast("저장하지 못했어요");
            }
        }
    }

    private void saveDataUrl(String url, String fallbackMime) {
        try {
            int comma = url.indexOf(',');
            if (comma < 0) throw new IllegalArgumentException("data URL 형식이 아니에요");
            String meta = url.substring(5, comma);
            String payload = url.substring(comma + 1);
            String mime = fallbackMime;
            boolean isBase64 = false;
            for (String part : meta.split(";")) {
                if ("base64".equalsIgnoreCase(part)) {
                    isBase64 = true;
                } else if (part.contains("/")) {
                    mime = part;
                }
            }
            if (mime == null || mime.trim().isEmpty()) mime = "image/jpeg";
            mime = mime.split(";")[0].trim();
            byte[] bytes = isBase64
                    ? Base64.decode(payload, Base64.DEFAULT)
                    : Uri.decode(payload).getBytes("UTF-8");
            saveBytes(bytes, defaultFileName(mime), mime);
        } catch (Exception e) {
            Log.w(TAG, "save data url failed", e);
            toast("이미지를 저장하지 못했어요");
        }
    }

    private void saveBlobUrl(String blobUrl, String mimeType) {
        String mime = (mimeType == null || mimeType.trim().isEmpty()) ? "image/jpeg" : mimeType.trim();
        String js = "(function(){"
                + "var u=" + jsString(blobUrl) + ";"
                + "fetch(u).then(function(r){return r.blob();}).then(function(b){"
                + "var fr=new FileReader();"
                + "fr.onload=function(){var s=String(fr.result);var i=s.indexOf(',');"
                + "if(i<0){SNSBoostApp.onError('blob');return;}"
                + "SNSBoostApp.saveBase64((b&&b.type)?b.type:" + jsString(mime) + ", s.slice(i+1));};"
                + "fr.onerror=function(){SNSBoostApp.onError('read');};"
                + "fr.readAsDataURL(b);"
                + "}).catch(function(e){SNSBoostApp.onError(String(e));});"
                + "})();";
        webView.evaluateJavascript(js, null);
    }

    private void enqueueHttpDownload(String url, String userAgent, String contentDisposition, String mimeType) {
        try {
            String safeMime = (mimeType == null || mimeType.trim().isEmpty())
                    ? "application/octet-stream" : mimeType.split(";")[0].trim();
            String fileName = fileNameFromDisposition(contentDisposition);
            if (fileName == null) {
                fileName = defaultFileName(safeMime);
            }
            DownloadManager.Request request = new DownloadManager.Request(Uri.parse(url));
            request.setMimeType(safeMime);
            if (userAgent != null) request.addRequestHeader("User-Agent", userAgent);
            request.setNotificationVisibility(DownloadManager.Request.VISIBILITY_VISIBLE_NOTIFY_COMPLETED);
            request.setDestinationInExternalPublicDir(Environment.DIRECTORY_DOWNLOADS, "SNS부스트/" + fileName);
            DownloadManager dm = (DownloadManager) getSystemService(DOWNLOAD_SERVICE);
            if (dm == null) throw new IllegalStateException("다운로드 관리자를 쓸 수 없어요");
            dm.enqueue(request);
            toast("다운로드를 시작했어요 · 다운로드/SNS부스트");
        } catch (Exception e) {
            Log.w(TAG, "http download failed", e);
            try {
                startActivity(new Intent(Intent.ACTION_VIEW, Uri.parse(url)));
            } catch (Exception ignored) {
                toast("저장하지 못했어요");
            }
        }
    }

    private void saveBytes(byte[] data, String fileName, String mime) {
        if (data == null || data.length == 0) {
            toast("저장할 내용이 없어요");
            return;
        }
        try {
            if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.Q) {
                ContentValues values = new ContentValues();
                values.put(MediaStore.MediaColumns.DISPLAY_NAME, fileName);
                values.put(MediaStore.MediaColumns.MIME_TYPE, mime);
                values.put(MediaStore.MediaColumns.RELATIVE_PATH, Environment.DIRECTORY_DOWNLOADS + "/SNS부스트");
                values.put(MediaStore.MediaColumns.IS_PENDING, 1);
                Uri item = getContentResolver().insert(MediaStore.Downloads.EXTERNAL_CONTENT_URI, values);
                if (item == null) throw new IllegalStateException("MediaStore insert 실패");
                try (OutputStream os = getContentResolver().openOutputStream(item)) {
                    if (os == null) throw new IllegalStateException("출력 스트림을 열 수 없어요");
                    os.write(data);
                    os.flush();
                }
                ContentValues done = new ContentValues();
                done.put(MediaStore.MediaColumns.IS_PENDING, 0);
                getContentResolver().update(item, done, null, null);
                toast("저장했어요 · 다운로드/SNS부스트");
            } else {
                if (checkSelfPermission(Manifest.permission.WRITE_EXTERNAL_STORAGE)
                        != PackageManager.PERMISSION_GRANTED) {
                    pendingLegacyBytes = data;
                    pendingLegacyName = fileName;
                    pendingLegacyMime = mime;
                    requestPermissions(new String[]{Manifest.permission.WRITE_EXTERNAL_STORAGE}, REQ_WRITE_STORAGE);
                    return;
                }
                writeToPublicDownloads(data, fileName);
                toast("저장했어요 · 다운로드/SNS부스트");
            }
        } catch (Exception e) {
            Log.w(TAG, "save bytes failed", e);
            toast("저장하지 못했어요 (" + e.getClass().getSimpleName() + ")");
        }
    }

    @SuppressWarnings("deprecation")
    private void writeToPublicDownloads(byte[] data, String fileName) throws Exception {
        File dir = new File(Environment.getExternalStoragePublicDirectory(Environment.DIRECTORY_DOWNLOADS), "SNS부스트");
        if (!dir.exists() && !dir.mkdirs()) throw new IllegalStateException("폴더를 만들 수 없어요");
        File out = new File(dir, fileName);
        try (FileOutputStream fos = new FileOutputStream(out)) {
            fos.write(data);
        }
    }

    @Override
    public void onRequestPermissionsResult(int requestCode, String[] permissions, int[] grantResults) {
        super.onRequestPermissionsResult(requestCode, permissions, grantResults);
        if (requestCode != REQ_WRITE_STORAGE) return;
        boolean granted = grantResults.length > 0 && grantResults[0] == PackageManager.PERMISSION_GRANTED;
        byte[] data = pendingLegacyBytes;
        String name = pendingLegacyName;
        pendingLegacyBytes = null;
        pendingLegacyName = null;
        pendingLegacyMime = null;
        if (!granted) {
            toast("저장하려면 사진·파일 접근 권한이 필요해요");
            return;
        }
        if (data != null && name != null) {
            try {
                writeToPublicDownloads(data, name);
                toast("저장했어요 · 다운로드/SNS부스트");
            } catch (Exception e) {
                toast("저장하지 못했어요");
            }
        }
    }

    private String fileNameFromDisposition(String disposition) {
        if (disposition == null) return null;
        try {
            String[] parts = disposition.split(";");
            for (String part : parts) {
                String p = part.trim();
                if (p.toLowerCase(Locale.ROOT).startsWith("filename=")) {
                    String name = p.substring("filename=".length()).trim().replace("\"", "");
                    if (name.startsWith("UTF-8''")) name = Uri.decode(name.substring(7));
                    name = name.replaceAll("[\\\\/:*?\"<>|]", "_");
                    if (!name.isEmpty()) return name;
                }
            }
        } catch (Exception ignored) {
        }
        return null;
    }

    private String defaultFileName(String mime) {
        String ext = MimeTypeMap.getSingleton().getExtensionFromMimeType(mime);
        if (ext == null) {
            if (mime.contains("jpeg")) ext = "jpg";
            else if (mime.contains("png")) ext = "png";
            else if (mime.contains("webp")) ext = "webp";
            else if (mime.contains("mp4")) ext = "mp4";
            else ext = "bin";
        }
        String stamp = new SimpleDateFormat("yyyyMMdd_HHmmss", Locale.KOREA).format(new Date());
        return "SNS부스트_" + stamp + "." + ext;
    }

    private static String jsString(String value) {
        if (value == null) return "''";
        String escaped = value.replace("\\", "\\\\").replace("'", "\\'")
                .replace("\n", "\\n").replace("\r", "");
        return "'" + escaped + "'";
    }

    /* ------------------------------------------------------- 페이지 다리 */

    public class AppBridge {
        @JavascriptInterface
        public void saveBase64(String mime, String base64) {
            try {
                if (base64 == null || base64.isEmpty()) {
                    toast("저장할 내용이 없어요");
                    return;
                }
                String m = (mime == null || mime.trim().isEmpty()) ? "image/jpeg" : mime.split(";")[0].trim();
                byte[] bytes = Base64.decode(base64, Base64.DEFAULT);
                saveBytes(bytes, defaultFileName(m), m);
            } catch (Exception e) {
                Log.w(TAG, "bridge save failed", e);
                toast("이미지를 저장하지 못했어요");
            }
        }

        @JavascriptInterface
        public void onError(String message) {
            toast("이미지를 저장하지 못했어요");
        }

        @JavascriptInterface
        public String appVersion() {
            return "3.0";
        }
    }

    /* ------------------------------------------------------------- 수명 */

    private void toast(String message) {
        runOnUiThread(() -> Toast.makeText(this, message, Toast.LENGTH_SHORT).show());
    }

    @Override
    protected void onSaveInstanceState(Bundle outState) {
        super.onSaveInstanceState(outState);
        if (webView != null) webView.saveState(outState);
    }

    @Override
    protected void onPause() {
        if (webView != null) webView.onPause();
        super.onPause();
    }

    @Override
    protected void onResume() {
        super.onResume();
        if (webView != null) webView.onResume();
    }

    @Override
    protected void onDestroy() {
        if (webView != null) {
            webView.setWebChromeClient(null);
            webView.destroy();
            webView = null;
        }
        super.onDestroy();
    }
}
