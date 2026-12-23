const documents = {
  proposal: { title: "程式設計專題提案書", pdf: "docs/Proposal.pdf", folder: "proposal", pages: 5 },
  report: { title: "YouTube Shorts 專案書面報告", pdf: "report/G03_Report.pdf", folder: "report", pages: 15 },
  slides: { title: "YouTube Shorts 觀看分析與預測系統簡報", pdf: "slides/G03_Slides.pdf", folder: "slides", pages: 12 },
};

const parameters = new URLSearchParams(location.search);
const currentDocument = documents[parameters.get("doc")];
const title = document.querySelector("[data-document-title]");
const downloadLink = document.querySelector("[data-download-link]");
const previousButton = document.querySelector("[data-previous]");
const nextButton = document.querySelector("[data-next]");
const pageCount = document.querySelector("[data-page-count]");
const pageImage = document.querySelector("[data-page-image]");
const pageLink = document.querySelector("[data-page-link]");
const pageCaption = document.querySelector("[data-page-caption]");
const errorMessage = document.querySelector("[data-preview-error]");

if (parameters.get("embed") === "1") {
  document.body.classList.add("document-preview-embedded");
}

if (!currentDocument) {
  errorMessage.hidden = false;
  errorMessage.textContent = "找不到這份文件的預覽設定。請返回 G03 成果首頁重新選擇。";
  previousButton.disabled = true;
  nextButton.disabled = true;
} else {
  let pageNumber = 1;
  document.title = `${currentDocument.title}｜G03 文件預覽`;
  title.textContent = currentDocument.title;
  downloadLink.href = currentDocument.pdf;
  downloadLink.download = "";

  function showPage() {
    const pageName = `page-${String(pageNumber).padStart(2, "0")}.jpg`;
    const imagePath = `assets/document-preview/${currentDocument.folder}/${pageName}`;
    pageImage.src = imagePath;
    pageImage.alt = `${currentDocument.title}第 ${pageNumber} 頁`;
    pageLink.href = imagePath;
    pageCount.value = `第 ${pageNumber} / ${currentDocument.pages} 頁`;
    pageCaption.textContent = `第 ${pageNumber} 頁（點擊圖片可另開大圖）`;
    previousButton.disabled = pageNumber === 1;
    nextButton.disabled = pageNumber === currentDocument.pages;
  }

  pageImage.addEventListener("error", () => {
    errorMessage.hidden = false;
    errorMessage.textContent = "頁面圖片載入失敗，請重新整理或下載原始 PDF。";
  });
  previousButton.addEventListener("click", () => {
    if (pageNumber > 1) {
      pageNumber -= 1;
      showPage();
    }
  });
  nextButton.addEventListener("click", () => {
    if (pageNumber < currentDocument.pages) {
      pageNumber += 1;
      showPage();
    }
  });
  showPage();
}
