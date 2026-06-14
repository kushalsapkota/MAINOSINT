# Keep the JS bridge methods (called from web app via window.NPBridge).
-keepclassmembers class com.nepalpolice.field.MainActivity$NPBridge {
    @android.webkit.JavascriptInterface <methods>;
}
