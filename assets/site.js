document.addEventListener('DOMContentLoaded',()=>{
  const buttons=[...document.querySelectorAll('.tab')];
  const pages=[...document.querySelectorAll('.page')];
  function switchTab(name){
    buttons.forEach(button=>button.classList.toggle('active',button.dataset.tab===name));
    pages.forEach(page=>page.classList.toggle('active',page.id===`page-${name}`));
    window.scrollTo({top:0,behavior:'smooth'});
  }
  buttons.forEach(button=>button.addEventListener('click',()=>switchTab(button.dataset.tab)));

  const courseStaticHost = location.hostname === 'infostat.nccu.edu.tw'
    && location.pathname.startsWith('/StatSoft115/03/');
  const note=document.getElementById('static-host-note');
  const frame=document.querySelector('#page-demo .embed-shell');
  const analyzerFrame=frame ? frame.querySelector('iframe') : null;
  const video=document.getElementById('project-video');
  const videoSource=video ? video.querySelector('source') : null;
  const hostedVideoUrl='https://media.githubusercontent.com/media/rsd2rc/YouTube-Shorts-Viewership-Analysis-and-Prediction-System/g03-submission-v2/media/project_video.mp4';
  const showStaticPreview=()=>{
    if(note) note.hidden=false;
    if(analyzerFrame) analyzerFrame.src=new URL('web/index.html',location.href).href;
    if(video && videoSource){
      videoSource.src=hostedVideoUrl;
      video.load();
    }
    const videoDownload=document.querySelector('[data-video-download]');
    if(videoDownload){
      videoDownload.href=hostedVideoUrl;
      videoDownload.removeAttribute('download');
      videoDownload.target='_blank';
      videoDownload.rel='noopener';
    }
  };
  const staticPreviewHost=courseStaticHost || location.protocol==='file:' || location.hostname.endsWith('.github.io');
  const loadLocalVideo=()=>{
    if(video && videoSource){
      videoSource.src=new URL('media/project_video.mp4',location.href).href;
      video.load();
    }
  };
  if(staticPreviewHost){
    showStaticPreview();
  }else{
    fetch(new URL('healthz',location.href),{cache:'no-store'})
      .then(response=>{
        if(!response.ok) throw new Error('Backend health check failed.');
        return response.text();
      })
      .then(body=>{
        if(body.trim()!=='ok') throw new Error('Backend health check returned an unexpected response.');
        loadLocalVideo();
      })
      .catch(showStaticPreview);
  }

  document.querySelectorAll('a[href="#page-demo"]').forEach(link=>{
    link.addEventListener('click',event=>{
      event.preventDefault();
      switchTab('demo');
    });
  });
});
