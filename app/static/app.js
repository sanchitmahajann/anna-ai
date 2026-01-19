/**
 * Anna AI - Product Image Transformer
 * Frontend application for image upload and processing
 */

class AnnaAI {
    constructor() {
        this.cards = {
            sketch: {
                element: document.getElementById('card-sketch'),
                input: document.querySelector('#card-sketch input'),
                preview: document.querySelector('#card-sketch .card-preview'),
                clearBtn: document.querySelector('#card-sketch .btn-clear-mini')
            },
            fabric: {
                element: document.getElementById('card-fabric'),
                input: document.querySelector('#card-fabric input'),
                preview: document.querySelector('#card-fabric .card-preview'),
                clearBtn: document.querySelector('#card-fabric .btn-clear-mini')
            },
            user_image: {
                element: document.getElementById('card-user'),
                input: document.querySelector('#card-user input'),
                preview: document.querySelector('#card-user .card-preview'),
                clearBtn: document.querySelector('#card-user .btn-clear-mini')
            }
        };

        this.elements = {
            transformBtn: document.getElementById('transformBtn'),
            resultSection: document.getElementById('resultSection'),
            resultImage: document.getElementById('resultImage'),
            downloadBtn: document.getElementById('downloadBtn'),
            analysisPanel: document.getElementById('analysisPanel'),
            analysisGrid: document.getElementById('analysisGrid'),
            errorToast: document.getElementById('errorToast'),
            errorMessage: document.getElementById('errorMessage'),
        };

        this.files = {
            sketch: null,
            fabric: null,
            user_image: null
        };

        this.resultUrl = null;
        this.init();
    }

    init() {
        this.bindEvents();
    }

    bindEvents() {
        // Bind events for each card
        Object.entries(this.cards).forEach(([type, card]) => {
            // Card click to trigger input
            card.element.addEventListener('click', (e) => {
                if (e.target !== card.clearBtn) {
                    card.input.click();
                }
            });

            // Input change
            card.input.addEventListener('change', (e) => {
                if (e.target.files.length > 0) {
                    this.handleFileSelect(type, e.target.files[0]);
                }
            });

            // Clear button
            card.clearBtn.addEventListener('click', (e) => {
                e.stopPropagation();
                this.clearCard(type);
                this.updateTransformButton();
            });

            // Drag and drop
            card.element.addEventListener('dragover', (e) => {
                e.preventDefault();
                card.element.style.borderColor = 'var(--accent-primary)';
            });

            card.element.addEventListener('dragleave', () => {
                card.element.style.borderColor = '';
            });

            card.element.addEventListener('drop', (e) => {
                e.preventDefault();
                card.element.style.borderColor = '';
                if (e.dataTransfer.files.length > 0) {
                    this.handleFileSelect(type, e.dataTransfer.files[0]);
                }
            });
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

    handleFileSelect(type, file) {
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

        this.files[type] = file;
        const card = this.cards[type];

        // Show preview
        const reader = new FileReader();
        reader.onload = (e) => {
            card.preview.src = e.target.result;
            card.element.classList.add('has-file');
        };
        reader.readAsDataURL(file);

        this.updateTransformButton();

        // Hide previous result if we change inputs
        this.elements.resultSection.classList.remove('visible');
    }

    clearCard(type) {
        this.files[type] = null;
        const card = this.cards[type];
        card.input.value = '';
        card.preview.src = '';
        card.element.classList.remove('has-file');
    }

    updateTransformButton() {
        const canTransform = this.files.sketch && this.files.fabric;
        this.elements.transformBtn.disabled = !canTransform;
    }

    async processImage() {
        if (!this.files.sketch || !this.files.fabric) return;

        // Show loading state
        this.elements.transformBtn.classList.add('loading');
        this.elements.transformBtn.disabled = true;

        try {
            const formData = new FormData();
            formData.append('sketch', this.files.sketch);
            formData.append('fabric', this.files.fabric);

            if (this.files.user_image) {
                formData.append('user_image', this.files.user_image);
            }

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
            this.updateTransformButton();
        }
    }

    showAnalysis(analysis) {
        this.elements.analysisGrid.innerHTML = '';

        const items = [
            { label: 'Subject', value: analysis.subject },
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
