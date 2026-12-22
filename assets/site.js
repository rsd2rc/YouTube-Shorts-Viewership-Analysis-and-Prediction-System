document.addEventListener('DOMContentLoaded',()=>{
  const buttons=[...document.querySelectorAll('.tab')];
  const pages=[...document.querySelectorAll('.page')];
  function switchTab(name){
    buttons.forEach(button=>button.classList.toggle('active',button.dataset.tab===name));
    pages.forEach(page=>page.classList.toggle('active',page.id===`page-${name}`));
    window.scrollTo({top:0,behavior:'smooth'});
  }
  buttons.forEach(button=>button.addEventListener('click',()=>switchTab(button.dataset.tab)));

  // The course host serves static files only; it cannot run the Python analyzer.
  const courseStaticHost = location.hostname === 'infostat.nccu.edu.tw'
    && location.pathname.startsWith('/StatSoft115/03/');
  if(courseStaticHost){
    const note=document.getElementById('static-host-note');
    const frame=document.querySelector('#page-demo .embed-shell');
    if(note) note.hidden=false;
    if(frame) frame.hidden=true;
    document.querySelectorAll('a[href="analyzer"]').forEach(link=>{
      link.href='#page-demo';
      link.addEventListener('click',()=>switchTab('demo'));
    });
  }
});
