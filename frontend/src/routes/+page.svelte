<script lang="ts">
    import { onMount } from 'svelte';
    import { slide } from 'svelte/transition';
    import { env } from '$env/dynamic/public';

    const API_URL = env.PUBLIC_API_URL || 'http://localhost:8000';


    let grade = $state('Year 12');
    let title = $state('');
    let topic = $state('');
    let difficulty = $state('Medium');
    let marks = $state(10);
    
    let pdfUrl = $state<string | null>(null);
    let loading = $state(false);
    let errorMessage = $state('');
    let visible = $state(false);
    let showPreview = $state(false);
    
    // Progress state
    let progress = $state(0);
    let statusMessage = $state('');
    let currentJobId = $state<string | null>(null);
    let showOptions = $state(false);

    onMount(() => {
        visible = true;
    });

    async function handleGenerate() {
        if (!topic || loading) return;

        loading = true;
        showPreview = false;
        errorMessage = '';
        progress = 0;
        statusMessage = 'Initializing...';
        
        if (pdfUrl) {
            window.URL.revokeObjectURL(pdfUrl);
            pdfUrl = null;
        }

        const finalTitle = title.trim() === '' ? 'Practice Exam' : title;

        try {
            const response = await fetch(`${API_URL}/api/generate`, {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ grade, title: finalTitle, topic, difficulty, marks, tutor_name: "" })
            });
            
            if (!response.ok) {
                const errorData = await response.json();
                throw new Error(errorData.detail || 'Failed to start generation');
            }

            const { job_id } = await response.json();
            currentJobId = job_id;
            await pollStatus(job_id);

        } catch (error) {
            console.error("Error connecting to backend:", error);
            if (error instanceof Error) {
                errorMessage = error.message;
            } else {
                errorMessage = "Failed to connect to the AI server.";
            }
            loading = false;
        }
    }

    async function handleCancel() {
        if (!currentJobId) return;
        try {
            await fetch(`${API_URL}/api/cancel/${currentJobId}`, { method: 'POST' });
            loading = false;
            statusMessage = 'Cancelled.';
        } catch (err) {
            console.error("Cancel error:", err);
        }
    }

    function togglePreview() {
        showPreview = !showPreview;
    }

    async function pollStatus(jobId: string) {
        const pollInterval = setInterval(async () => {
            if (!loading && statusMessage === 'Cancelled.') {
                clearInterval(pollInterval);
                return;
            }
            try {
                const response = await fetch(`${API_URL}/api/status/${jobId}`);
                if (!response.ok) return;
                
                const data = await response.json();
                progress = data.progress;
                statusMessage = data.message || 'Processing...';

                if (data.status === 'completed' || data.status === 'completed_with_errors') {
                    clearInterval(pollInterval);
                    if (data.status === 'completed_with_errors') {
                        errorMessage = data.error;
                    }
                    await downloadPdf(jobId);
                } else if (data.status === 'failed') {
                    clearInterval(pollInterval);
                    errorMessage = data.error || 'Generation failed.';
                    loading = false;
                }
            } catch (err) {
                console.error("Poll error:", err);
            }
        }, 1000);
    }

    async function downloadPdf(jobId: string) {
        try {
            const response = await fetch(`${API_URL}/api/download/${jobId}`);
            if (!response.ok) throw new Error('Failed to download PDF');
            
            const blob = await response.blob();
            pdfUrl = window.URL.createObjectURL(blob);
            loading = false;
        } catch (err) {
            if (err instanceof Error) {
                errorMessage = err.message;
            } else {
                errorMessage = 'Failed to download PDF';
            }
            loading = false;
        }
    }

    function handleKeydown(event: KeyboardEvent) {
        if (event.key === 'Enter' && !event.shiftKey) {
            event.preventDefault();
            const target = event.target as HTMLElement;
            target.blur();
            handleGenerate();
        }
    }
</script>

<div class="app-wrapper">
    <div class="app-content">
        <main class="left-panel {visible ? 'fade-in' : ''}">
            <div class="panel-spacer active"></div>
            <header class="page-header">
                <div class="header-main">
                    <h1>luma</h1>
                    <button class="options-text-toggle" onclick={() => showOptions = !showOptions} aria-expanded={showOptions}>
                        Options
                        <svg class="chevron-small {showOptions ? 'rotate' : ''}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5">
                            <polyline points="6 9 12 15 18 9"></polyline>
                        </svg>
                    </button>
                </div>
            </header>
            
            {#if showOptions}
                <div class="options-dropdown" transition:slide={{ duration: 400 }}>
                    <div class="options-bar bubble">
                        <div class="field">
                            <label for="grade">Grade</label>
                            <select id="grade" bind:value={grade}>
                                <option value="Year 9">Year 9</option>
                                <option value="Year 10">Year 10</option>
                                <option value="Year 11">Year 11</option>
                                <option value="Year 12">Year 12</option>
                            </select>
                        </div>
                        <div class="divider"></div>
                        <div class="field title-field">
                            <label for="title">Title</label>
                            <input id="title" type="text" bind:value={title} placeholder="Practice Exam" />
                        </div>
                        <div class="divider"></div>
                        <div class="field">
                            <label for="difficulty">Level</label>
                            <select id="difficulty" bind:value={difficulty}>
                                <option value="Easy">Easy</option>
                                <option value="Medium">Medium</option>
                                <option value="Hard">Hard</option>
                            </select>
                        </div>
                        <div class="divider"></div>
                        <div class="field marks-field">
                            <label for="marks">Marks</label>
                            <input id="marks" type="number" bind:value={marks} min="1" max="100" />
                        </div>
                    </div>
                </div>
            {/if}

            <div class="prompt-bubble bubble">
                <div class="field prompt-field">
                    <label for="topic">Instructions</label>
                    <textarea id="topic" bind:value={topic} placeholder="Describe the focus of your worksheet..." rows="5" onkeydown={handleKeydown}></textarea>
                </div>

                {#if loading}
                    <div class="prompt-status-area" transition:slide>
                        <div class="progress-bar-container">
                            <div class="progress-bar" style="width: {progress * 100}%"></div>
                        </div>
                        <div class="status-content">
                            <p>{statusMessage} ({Math.round(progress * 100)}%)</p>
                            <button class="cancel-btn-small" onclick={handleCancel}>Cancel</button>
                        </div>
                    </div>
                {:else if pdfUrl}
                    <div class="prompt-result-actions" transition:slide>
                        <a href={pdfUrl} download="Worksheet.pdf" class="download-link">Download</a>
                        <button class="action-btn" onclick={togglePreview}>
                            Open Preview
                        </button>
                    </div>
                {/if}

                <button class="send-btn" onclick={handleGenerate} disabled={loading || !topic}>
                    {#if loading}
                        <div class="spinner"></div>
                    {:else}
                        <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5"><line x1="22" y1="2" x2="11" y2="13"></line><polygon points="22 2 15 22 11 13 2 9 22 2"></polygon></svg>
                    {/if}
                </button>
            </div>

            {#if errorMessage}
                <div class="error-bubble bubble">
                    <h3>Errors</h3>
                    <p>{errorMessage}</p>
                </div>
            {/if}
            <div class="panel-spacer active"></div>
        </main>
    </div>
</div>

{#if showPreview}
    <div class="modal-overlay" onclick={togglePreview} transition:slide={{ axis: 'y' }}>
        <div class="modal-content" onclick={(e) => e.stopPropagation()}>
            <button class="modal-close-btn" onclick={togglePreview} aria-label="Close preview">
                <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5"><line x1="18" y1="6" x2="6" y2="18"></line><line x1="6" y1="6" x2="18" y2="18"></line></svg>
            </button>
            {#if pdfUrl}
                <iframe src={pdfUrl} title="Document Preview" class="pdf-frame"></iframe>
            {/if}
        </div>
    </div>
{/if}

<style>
    .app-wrapper { display: flex; align-items: center; justify-content: center; width: 100vw; height: 100vh; }
    .app-content { display: flex; width: 100%; max-width: 750px; height: 90vh; transition: all 0.7s cubic-bezier(0.16, 1, 0.3, 1); gap: 0; }

    .left-panel { 
        flex: 1; 
        opacity: 0; 
        transform: translateY(10px); 
        transition: opacity 0.6s, transform 0.6s; 
        display: flex; 
        flex-direction: column; 
        overflow-y: auto; 
        padding: 4px 8px;
        min-width: 650px;
        align-items: center;
    }
    
    .panel-spacer {
        flex: 0;
        transition: flex 0.7s cubic-bezier(0.16, 1, 0.3, 1);
    }
    .panel-spacer.active {
        flex: 1;
    }
    .fade-in { opacity: 1; transform: translateY(0); }

    .page-header { margin-bottom: 1rem; width: 100%; max-width: 650px; }
    .page-header h1 { color: var(--text-tertiary); font-weight: 500; }
    .header-main { display: flex; align-items: baseline; justify-content: center; gap: 1.5rem; width: 100%; }

    .options-text-toggle {
        background: transparent;
        border: none;
        color: var(--text-tertiary);
        cursor: pointer;
        font-family: inherit;
        font-size: 16px;
        font-weight: 600;
        text-transform: uppercase;
        letter-spacing: 0.1em;
        display: flex;
        align-items: center;
        gap: 0.5rem;
        padding: 0.5rem 0;
        transition: color 0.2s;
    }
    .options-text-toggle:hover { color: var(--text-secondary); }
    
    .chevron-small { width: 16px; height: 16px; transition: transform 0.3s cubic-bezier(0.16, 1, 0.3, 1); }
    .chevron-small.rotate { transform: rotate(180deg); }

    .options-dropdown { margin-bottom: 1rem; overflow: hidden; width: 100%; max-width: 650px; }

    .bubble { 
        background: var(--bg-primary); 
        border: 1px solid var(--color-accent3); 
        margin-bottom: 1rem; 
        border-radius: 1em; 
        box-shadow: 0 4px 20px rgba(47, 43, 39, 0.05); 
        box-sizing: border-box; 
        width: 100%; 
        max-width: 650px; 
        transition: border-color 0.2s ease, box-shadow 0.2s ease;
    }
    .bubble:hover { border-color: var(--color-accent2); }
    .bubble:focus-within { border-color: var(--color-accent); box-shadow: 0 4px 20px rgba(47, 43, 39, 0.08); }
    
    .options-bar { 
        display: flex; 
        align-items: center; 
        justify-content: space-between; 
        padding: 1.25rem 2rem; 
        border-radius: 1em; 
        margin-bottom: 0;
    }
    .divider { width: 1px; height: 32px; background: var(--color-accent3); margin: 0 0.5rem; }
    
    .prompt-bubble { padding: 1.5rem 2rem; position: relative; padding-bottom: 5.5rem; }
    .prompt-result-actions { position: absolute; bottom: 1.5rem; left: 1.5rem; display: flex; align-items: center; gap: 1.5rem; }
    .prompt-status-area { position: absolute; bottom: 1.5rem; left: 1.5rem; right: 6rem; display: flex; flex-direction: column; gap: 0.75rem; }
    .error-bubble { padding: 1.5rem 2rem; }

    .field { display: flex; flex-direction: column; }
    .title-field { flex: 1; }
    .marks-field { width: 90px; }
    
    label { font-size: 13px; font-weight: 600; color: var(--text-secondary); text-transform: uppercase; letter-spacing: 0.1em; margin-bottom: 4px; opacity: 0.8; }
    input, select, textarea { width: 100%; padding: 4px 0; font-size: 18px; background: transparent; border: none; color: var(--color-accent2); font-family: inherit; }
    input:focus, select:focus, textarea:focus { outline: none; }
    textarea { resize: none; font-size: 18px; padding-top: 12px; }
    textarea::placeholder { font-size: 18px; }

    .send-btn { position: absolute; bottom: 1.5rem; right: 1.5rem; width: 56px; height: 56px; border-radius: 50%; background: var(--color-accent); border: none; color: var(--color-bg-dark); cursor: pointer; transition: all 0.2s; display: flex; align-items: center; justify-content: center; }
    .send-btn:hover:not(:disabled) { transform: translateY(-2px); filter: brightness(1.1); }
    .send-btn:disabled { background: var(--color-accent3); color: var(--color-accent2); opacity: 0.5; }
    .send-btn svg { width: 22px; height: 22px; }

    .pdf-frame { flex: 1; border: none; background: white; width: 100%; height: 100%; }
    
    .status-content { display: flex; align-items: center; justify-content: space-between; }
    .status-content p { margin: 0; font-size: 18px; color: var(--text-secondary); }

    .progress-bar-container { width: 100%; height: 6px; background: var(--color-accent3); border-radius: var(--radius-full); overflow: hidden; }
    .progress-bar { height: 100%; background: var(--color-accent); transition: width 0.4s; }
    
    .cancel-btn-small { background: transparent; border: 1px solid var(--color-accent3); color: var(--text-secondary); padding: 6px 14px; border-radius: var(--radius-full); cursor: pointer; font-size: 14px; transition: all 0.2s; }
    .cancel-btn-small:hover { border-color: var(--accent-danger); color: var(--accent-danger); }

    .download-link { color: var(--color-accent); text-decoration: none; font-weight: 500; font-size: 18px; border-bottom: 1px solid transparent; transition: border 0.2s; }
    .download-link:hover { border-color: var(--color-accent); }
    .action-btn { background: transparent; border: 1px solid var(--color-accent3); color: var(--text-primary); padding: 8px 16px; border-radius: var(--radius-full); cursor: pointer; font-size: 15px; transition: all 0.2s; font-family: inherit; }
    .action-btn:hover { border-color: var(--color-accent); background: rgba(0, 0, 0, 0.05); }

    .error-bubble h3 { margin: 0 0 0.5rem 0; font-weight: 600; color: var(--accent-danger); }
    .error-bubble p { margin: 0; font-size: 18px; color: var(--text-secondary); }

    .modal-overlay {
        position: fixed;
        top: 0;
        left: 0;
        width: 100vw;
        height: 100vh;
        background: rgba(248, 245, 237, 0.85);
        backdrop-filter: blur(12px);
        display: flex;
        align-items: center;
        justify-content: center;
        z-index: 2000;
        padding: 2rem;
        box-sizing: border-box;
    }

    .modal-content {
        width: 100%;
        max-width: 1200px;
        height: 100%;
        background: var(--bg-primary);
        border: 1px solid var(--color-accent3);
        border-radius: var(--radius-lg);
        position: relative;
        overflow: hidden;
        box-shadow: 0 20px 50px rgba(47, 43, 39, 0.12);
    }

    .modal-close-btn {
        position: absolute;
        top: 1.5rem;
        right: 1.5rem;
        width: 40px;
        height: 40px;
        border-radius: 50%;
        background: var(--color-accent3);
        border: none;
        color: var(--color-bg-light);
        cursor: pointer;
        display: flex;
        align-items: center;
        justify-content: center;
        transition: all 0.2s;
        z-index: 2001;
    }
    .modal-close-btn:hover { background: var(--color-accent); color: var(--color-bg-dark); transform: rotate(90deg); }

    .spinner { width: 24px; height: 24px; border: 2px solid rgba(0,0,0,0.1); border-radius: 50%; border-top-color: var(--color-accent); animation: spin 0.8s linear infinite; }
    @keyframes spin { to { transform: rotate(360deg); } }
</style>
