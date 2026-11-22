package in.sandssoftware.workforce;

/** Intercept only generated CSV downloads in the authenticated first-party page. */
final class DownloadBridge {
    static final String SCRIPT = """
    (()=>{
      if(window!==top||location.origin!=='https://app.sandssoftware.in')return;
      const original=HTMLAnchorElement.prototype.click;
      function save(a){
        if(!a.download.toLowerCase().endsWith('.csv')||!a.href.startsWith('blob:'))return false;
        // Start reading before the caller revokes its object URL.
        fetch(a.href).then(r=>{if(!r.ok)throw Error('Read failed');return r.blob();}).then(blob=>{
          if(blob.size>8*1024*1024)throw Error('CSV exceeds 8 MB; download using the website.');
          const reader=new FileReader();reader.onload=()=>WorkforceNative.postMessage(JSON.stringify({action:'saveFile',name:a.download,data:String(reader.result).split(',')[1]}));
          reader.onerror=()=>alert('CSV could not be read. Please retry.');reader.readAsDataURL(blob);
        }).catch(e=>alert('CSV download failed: '+e.message));return true;
      }
      HTMLAnchorElement.prototype.click=function(){if(!save(this))return original.call(this);};
      document.addEventListener('click',e=>{const a=e.target.closest&&e.target.closest('a[download]');if(a&&save(a)){e.preventDefault();e.stopImmediatePropagation();}},true);
    })();
    """;
}
