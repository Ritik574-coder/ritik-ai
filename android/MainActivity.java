package ai.ritik.workspace;

import android.app.*;
import android.content.*;
import android.graphics.*;
import android.net.Uri;
import android.os.*;
import android.security.keystore.*;
import android.util.Base64;
import android.view.*;
import android.webkit.*;
import org.json.*;
import java.io.*;
import java.net.*;
import java.nio.charset.StandardCharsets;
import java.security.KeyStore;
import java.util.*;
import java.util.concurrent.*;
import javax.crypto.*;
import javax.crypto.spec.GCMParameterSpec;
import javax.net.ssl.HttpsURLConnection;

/** Serves only packaged assets. Only the fixed HTTPS destinations below can receive keys. */
public final class MainActivity extends Activity {
    static final String BASE="https://appassets.androidplatform.net/";
    WebView browser;
    ValueCallback<Uri[]> fileResult;
    String exportText;
    JSONObject services;
    final ExecutorService jobs=Executors.newFixedThreadPool(3);
    final Map<String,String> temporary=new ConcurrentHashMap<>();
    SharedPreferences storage;

    static byte[] bytes(InputStream source,int limit) throws IOException {
        try(InputStream input=source; ByteArrayOutputStream out=new ByteArrayOutputStream()){
            byte[] buffer=new byte[8192];
            int n;
            while((n=input.read(buffer))!=-1){
                if(out.size()+n>limit) throw new IOException("size");
                out.write(buffer,0,n);
            }
            return out.toByteArray();
        }
    }

    protected void onCreate(Bundle saved) {
        super.onCreate(saved);
        storage=getSharedPreferences("ritik-private",MODE_PRIVATE);
        try {
            services=new JSONObject(new String(bytes(getAssets().open("endpoints.json"),32768),StandardCharsets.UTF_8));
        } catch(Exception e){throw new IllegalStateException("Cannot load provider catalog");}
        browser=new WebView(this);
        browser.setBackgroundColor(Color.rgb(12,16,19));
        browser.setOnApplyWindowInsetsListener((v,i)->{
            v.setPadding(i.getSystemWindowInsetLeft(),i.getSystemWindowInsetTop(),i.getSystemWindowInsetRight(),i.getSystemWindowInsetBottom());
            return i.consumeSystemWindowInsets();
        });
        WebSettings s=browser.getSettings();
        s.setAllowFileAccess(false);
        s.setAllowContentAccess(false);
        s.setMixedContentMode(WebSettings.MIXED_CONTENT_NEVER_ALLOW);
        s.setJavaScriptEnabled(true);
        s.setSaveFormData(false);
        s.setCacheMode(WebSettings.LOAD_NO_CACHE);
        s.setGeolocationEnabled(false);
        browser.setWebViewClient(new WebViewClient(){
            public WebResourceResponse shouldInterceptRequest(WebView v, WebResourceRequest req){
                String url=req.getUrl().toString();
                if(url.startsWith(BASE)){
                    String path=url.substring(BASE.length());
                    if(path.matches("[A-Za-z0-9_-]+[.](html|js|css|svg|woff2)")){
                        String type=path.endsWith(".js")?"text/javascript":path.endsWith(".css")?"text/css":path.endsWith(".svg")?"image/svg+xml":path.endsWith(".woff2")?"font/woff2":"text/html";
                        try{return new WebResourceResponse(type,path.endsWith(".woff2")?null:"UTF-8",getAssets().open(path));}
                        catch(IOException ignored){}
                    }
                }
                return new WebResourceResponse("text/plain","UTF-8",403,"Blocked",null,new ByteArrayInputStream(new byte[0]));
            }
            public boolean shouldOverrideUrlLoading(WebView v, WebResourceRequest request){
                Uri uri=request.getUrl();
                if(request.hasGesture()&&"https".equals(uri.getScheme())&&uri.getHost()!=null&&!uri.toString().startsWith(BASE)){
                    try{startActivity(new Intent(Intent.ACTION_VIEW,uri).addCategory(Intent.CATEGORY_BROWSABLE));}
                    catch(ActivityNotFoundException ignored){}
                }
                return true;
            }
        });
        browser.setWebChromeClient(new WebChromeClient(){
            public boolean onShowFileChooser(WebView v,ValueCallback<Uri[]> cb,FileChooserParams params){
                if(fileResult!=null)fileResult.onReceiveValue(null);
                fileResult=cb;
                try {startActivityForResult(new Intent(Intent.ACTION_OPEN_DOCUMENT).addCategory(Intent.CATEGORY_OPENABLE).setType("*/*").putExtra(Intent.EXTRA_ALLOW_MULTIPLE,params.getMode()==FileChooserParams.MODE_OPEN_MULTIPLE),17);}
                catch(ActivityNotFoundException e){fileResult=null;cb.onReceiveValue(null);}
                return true;
            }
        });
        browser.addJavascriptInterface(new Local(),"Ritik");
        setContentView(browser);
        browser.loadUrl(BASE+"index.html");
    }

    protected void onActivityResult(int code,int result,Intent data) {
        super.onActivityResult(code,result,data);
        Uri uri=result==RESULT_OK && data!=null ? data.getData():null;
        if(uri!=null && !"content".equals(uri.getScheme()))uri=null;
        if(code==17 && fileResult!=null){
            ArrayList<Uri> selected=new ArrayList<>();
            ClipData files=result==RESULT_OK && data!=null?data.getClipData():null;
            if(files!=null){
                for(int i=0;i<files.getItemCount() && selected.size()<31;i++){
                    Uri entry=files.getItemAt(i).getUri();
                    if(entry!=null && "content".equals(entry.getScheme()) && !selected.contains(entry))selected.add(entry);
                }
            }
            if(selected.isEmpty()&&uri!=null)selected.add(uri);
            fileResult.onReceiveValue(selected.isEmpty()?null:selected.toArray(new Uri[0]));
            fileResult=null;
        }else if(code==18){
            if(uri!=null && exportText!=null){
                try(OutputStream out=getContentResolver().openOutputStream(uri,"wt")){
                    out.write(exportText.getBytes(StandardCharsets.UTF_8));
                }catch(Exception e){android.widget.Toast.makeText(this,"Could not save the file",android.widget.Toast.LENGTH_LONG).show();}
            }
            exportText=null;
        }
    }
    protected void onDestroy(){
        jobs.shutdownNow();
        temporary.clear();
        browser.removeJavascriptInterface("Ritik");
        browser.destroy();
        super.onDestroy();
    }

    private synchronized SecretKey key() throws Exception {
        KeyStore ks=KeyStore.getInstance("AndroidKeyStore");ks.load(null);
        String name="ritik-ai-storage";
        if(ks.containsAlias(name))return (SecretKey)ks.getKey(name,null);
        KeyGenerator g=KeyGenerator.getInstance(KeyProperties.KEY_ALGORITHM_AES,"AndroidKeyStore");
        g.init(new KeyGenParameterSpec.Builder(name,KeyProperties.PURPOSE_ENCRYPT|KeyProperties.PURPOSE_DECRYPT)
            .setBlockModes(KeyProperties.BLOCK_MODE_GCM).setEncryptionPaddings(KeyProperties.ENCRYPTION_PADDING_NONE).build());
        return g.generateKey();
    }
    private String load(String name) throws Exception {
        String raw=storage.getString(name,null);
        if(raw==null)return "";
        String[] b=raw.split(":",2);
        Cipher c=Cipher.getInstance("AES/GCM/NoPadding");
        c.init(Cipher.DECRYPT_MODE,key(),new GCMParameterSpec(128,Base64.decode(b[0],Base64.NO_WRAP)));
        c.updateAAD(name.getBytes(StandardCharsets.UTF_8));
        return new String(c.doFinal(Base64.decode(b[1],Base64.NO_WRAP)),StandardCharsets.UTF_8);
    }
    private void save(String name,String value) throws Exception {
        Cipher c=Cipher.getInstance("AES/GCM/NoPadding");c.init(Cipher.ENCRYPT_MODE,key());
        c.updateAAD(name.getBytes(StandardCharsets.UTF_8));
        String raw=Base64.encodeToString(c.getIV(),Base64.NO_WRAP)+":"+Base64.encodeToString(c.doFinal(value.getBytes(StandardCharsets.UTF_8)),Base64.NO_WRAP);
        if(!storage.edit().putString(name,raw).commit())throw new IOException();
    }

    private String request(String service,String query,String payload,boolean session) throws Exception {
        String q=URLEncoder.encode(query,"UTF-8"),url;
        boolean search=!query.isEmpty();
        if(search){
            if(query.length()>240)throw new IOException();
            switch(service){
                case "Wikipedia":url="https://"+(query.matches(".*[ऀ-ॿ].*")?"hi":"en")+".wikipedia.org/w/api.php?action=query&generator=search&gsrlimit=4&prop=extracts&exintro=1&explaintext=1&exchars=1100&exlimit=4&format=json&formatversion=2&gsrsearch="+q;break;
                case "GitHub":url="https://api.github.com/search/repositories?per_page=4&q="+q+"+archived%3Afalse+fork%3Afalse";break;
                case "Crossref":url="https://api.crossref.org/works?rows=4&select=title,DOI,abstract,published&query.bibliographic="+q;break;
                case "Brave":url="https://api.search.brave.com/res/v1/web/search?count=6&safesearch=moderate&text_decorations=false&q="+q;break;
                default:throw new IOException();
            }
        }else{
            if(!services.has(service)||service.equals("Brave")||payload.length()>160000)throw new IOException();
            url=services.getString(service);
        }
        HttpsURLConnection conn=(HttpsURLConnection)new URL(url).openConnection();
        try{
            conn.setInstanceFollowRedirects(false);
            conn.setConnectTimeout(12000);
            conn.setReadTimeout(search?16000:120000);
            conn.setUseCaches(false);
            conn.setRequestProperty("Accept","application/json");
            conn.setRequestProperty("User-Agent","RitikAI/1.0 (Android)");
            if((!search||service.equals("Brave"))&&!service.equals("__reports")){
                String secret=session ? temporary.get(service):load("key:"+service);
                if(secret==null||secret.isEmpty())throw new IOException();
                if(service.equals("Brave"))conn.setRequestProperty("X-Subscription-Token",secret);
                else if(service.equals("Claude")){
                    conn.setRequestProperty("x-api-key",secret);
                    conn.setRequestProperty("anthropic-version","2023-06-01");
                }else if(service.equals("Sarvam"))conn.setRequestProperty("api-subscription-key",secret);
                else conn.setRequestProperty("Authorization","Bearer "+secret);
            }
            if(!search){
                byte[] data=payload.getBytes(StandardCharsets.UTF_8);
                conn.setRequestMethod("POST");conn.setDoOutput(true);conn.setFixedLengthStreamingMode(data.length);
                conn.setRequestProperty("Content-Type","application/json");
                try(OutputStream out=conn.getOutputStream()){out.write(data);}
            }
            if(conn.getResponseCode()!=200)throw new IOException();
            return new String(bytes(conn.getInputStream(),2000000),StandardCharsets.UTF_8);
        }finally{conn.disconnect();}
    }

    public final class Local {
        @JavascriptInterface public String readState(){
            try{return load("state");}catch(Exception e){return "!";}
        }
        @JavascriptInterface public boolean writeState(String state){
            try{save("state",state);return true;}catch(Exception e){return false;}
        }
        @JavascriptInterface public boolean storeKey(String p,String value,boolean session){
            if(!services.has(p)||!value.matches("[!-~]{4,512}"))return false;
            try{
                if(session)temporary.put(p,value);
                else{save("key:"+p,value);temporary.remove(p);}
                return true;
            }catch(Exception e){return false;}
        }
        @JavascriptInterface public boolean removeKey(String p,boolean session){
            if(!services.has(p))return false;
            temporary.remove(p);
            return session||storage.edit().remove("key:"+p).commit();
        }
        @JavascriptInterface public void export(String value){
            runOnUiThread(()->{
                exportText=value;
                try{startActivityForResult(new Intent(Intent.ACTION_CREATE_DOCUMENT).setType("text/markdown").addCategory(Intent.CATEGORY_OPENABLE).putExtra(Intent.EXTRA_TITLE,"chat.md"),18);}
                catch(ActivityNotFoundException e){exportText=null;}
            });
        }
        @JavascriptInterface public void fetch(int id,String service,String query,String payload,boolean session){
            jobs.execute(()->{
                String response=null;
                try{response=request(service,query,payload,session);}catch(Exception ignored){}
                final String result=response==null?"null":JSONObject.quote(response);
                runOnUiThread(()->{if(!isDestroyed())browser.evaluateJavascript("window.receive("+id+","+result+")",null);});
            });
        }
    }
}
