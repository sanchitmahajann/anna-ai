/**
 * Anna AI - Product Image Transformer
 * Frontend application for image upload and processing
 */

class AnnaAI {
    constructor() {
        this.elements = {
            uploadArea: document.getElementById('uploadArea'),
            fileInput: document.getElementById('fileInput'),
            previewContainer: document.getElementById('previewContainer'),
            previewImage: document.getElementById('previewImage'),
            clearBtn: document.getElementById('clearBtn'),
            transformBtn: document.getElementById('transformBtn'),
            resultSection: document.getElementById('resultSection'),
            resultImage: document.getElementById('resultImage'),
            downloadBtn: document.getElementById('downloadBtn'),
            analysisPanel: document.getElementById('analysisPanel'),
            analysisGrid: document.getElementById('analysisGrid'),
            errorToast: document.getElementById('errorToast'),
            errorMessage: document.getElementById('errorMessage'),
        };

        this.selectedFile = null;
        this.resultUrl = null;

        this.init();
    }

    init() {
        this.bindEvents();
    }

    bindEvents() {
        // Upload area click
        this.elements.uploadArea.addEventListener('click', () => {
            this.elements.fileInput.click();
        });

        // File input change
        this.elements.fileInput.addEventListener('change', (e) => {
            if (e.target.files.length > 0) {
                this.handleFileSelect(e.target.files[0]);
            }
        });

        // Drag and drop
        this.elements.uploadArea.addEventListener('dragover', (e) => {
            e.preventDefault();
            this.elements.uploadArea.classList.add('drag-over');
        });

        this.elements.uploadArea.addEventListener('dragleave', () => {
            this.elements.uploadArea.classList.remove('drag-over');
        });

        this.elements.uploadArea.addEventListener('drop', (e) => {
            e.preventDefault();
            this.elements.uploadArea.classList.remove('drag-over');
            
            if (e.dataTransfer.files.length > 0) {
                this.handleFileSelect(e.dataTransfer.files[0]);
            }
        });

        // Clear button
        this.elements.clearBtn.addEventListener('click', (e) => {
            e.stopPropagation();
            this.clearSelection();
        });

        // Transform button
        this.elements.transformBtn.addEventListener('click', () => {
            this.processImage();
        });

        // Download button
        this.elements.downloadBtn.addEventListener('click', () => {
            this.downloadResult();
        });
    }

    handleFileSelect(file) {
        // Validate file type
        const allowedTypes = ['image/jpeg', 'image/png', 'image/webp'];
        if (!allowedTypes.includes(file.type)) {
            this.showError('Please select a JPEG, PNG, or WebP image.');
            return;
        }

        // Validate file size (5MB)
        const maxSize = 5 * 1024 * 1024;
        if (file.size > maxSize) {
            this.showError('File size must be less than 5MB.');
            return;
        }

        this.selectedFile = file;

        // Show preview
        const reader = new FileReader();
        reader.onload = (e) => {
            this.elements.previewImage.src = e.target.result;
            this.elements.previewContainer.classList.add('visible');
            this.elements.uploadArea.style.display = 'none';
            this.elements.transformBtn.disabled = false;
        };
        reader.readAsDataURL(file);

        // Hide previous result
        this.elements.resultSection.classList.remove('visible');
        this.elements.analysisPanel.classList.remove('visible');
    }

    clearSelection() {
        this.selectedFile = null;
        this.elements.fileInput.value = '';
        this.elements.previewContainer.classList.remove('visible');
        this.elements.uploadArea.style.display = 'block';
        this.elements.transformBtn.disabled = true;
        this.elements.resultSection.classList.remove('visible');
        this.elements.analysisPanel.classList.remove('visible');
    }

    async processImage() {
        if (!this.selectedFile) return;

        // Show loading state
        this.elements.transformBtn.classList.add('loading');
        this.elements.transformBtn.disabled = true;

        try {
            const formData = new FormData();
            formData.append('image', this.selectedFile);
            formData.append('include_analysis', 'true');

            const response = await fetch('/process-image', {
                method: 'POST',
                body: formData,
            });

            const data = await response.json();

            if (!response.ok) {
                throw new Error(data.error || 'Processing failed');
            }

            // Show result
            this.resultUrl = data.image_url;
            this.elements.resultImage.src = data.image_url;
            this.elements.resultSection.classList.add('visible');

            // Show analysis if available
            if (data.analysis) {
                this.showAnalysis(data.analysis);
            }

        } catch (error) {
            this.showError(error.message);
        } finally {
            this.elements.transformBtn.classList.remove('loading');
            this.elements.transformBtn.disabled = false;
        }
    }

    showAnalysis(analysis) {
        this.elements.analysisGrid.innerHTML = '';

        const items = [
            { label: 'Subject', value: analysis.subject },
            { label: 'Category', value: analysis.category },
            { label: 'Style', value: analysis.style },
            { label: 'Backdrop', value: analysis.backdrop },
            { label: 'Lighting', value: analysis.lighting },
        ];

        items.forEach(item => {
            if (item.value) {
                const el = document.createElement('div');
                el.className = 'analysis-item';
                el.innerHTML = `
                    <div class="label">${item.label}</div>
                    <div class="value">${item.value}</div>
                `;
                this.elements.analysisGrid.appendChild(el);
            }
        });

        this.elements.analysisPanel.classList.add('visible');
    }

    async downloadResult() {
        if (!this.resultUrl) return;

        try {
            const response = await fetch(this.resultUrl);
            const blob = await response.blob();
            
            // Create download link
            const url = window.URL.createObjectURL(blob);
            const a = document.createElement('a');
            a.href = url;
            a.download = `anna-ai-${Date.now()}.jpg`;
            document.body.appendChild(a);
            a.click();
            document.body.removeChild(a);
            window.URL.revokeObjectURL(url);
        } catch (error) {
            this.showError('Failed to download image');
        }
    }

    showError(message) {
        this.elements.errorMessage.textContent = message;
        this.elements.errorToast.classList.add('visible');

        setTimeout(() => {
            this.elements.errorToast.classList.remove('visible');
        }, 4000);
    }
}

// Initialize app when DOM is ready
document.addEventListener('DOMContentLoaded', () => {
    new AnnaAI();
});
