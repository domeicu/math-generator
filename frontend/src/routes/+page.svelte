<script lang="ts">
    import { onMount } from 'svelte';
    import { slide } from 'svelte/transition';

    let grade = $state('Year 11');
    let tutorName = $state('');
    let topic = $state('');
    let difficulty = $state('Medium');
    let marks = $state(10);
    
    let pdfUrl = $state<string | null>(null);
    let loading = $state(false);
    let errorMessage = $state('');
    let visible = $state(false);
    let hasGenerated = $state(false);
    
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
        hasGenerated = true;
        errorMessage = '';
        progress = 0;
        statusMessage = 'Initializing...';
        
        if (pdfUrl) {
            window.URL.revokeObjectURL(pdfUrl);
            pdfUrl = null;
        }

        try {
            const response = await fetch('http://localhost:8000/api/generate', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ grade, topic, difficulty, marks, tutor_name: tutorName })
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
            await fetch(`http://localhost:8000/api/cancel/${currentJobId}`, { method: 'POST' });
            loading = false;
            statusMessage = 'Cancelled.';
        } catch (err) {
            console.error("Cancel error:", err);
        }
    }

    function closePreview() {
        hasGenerated = false;
    }

    async function pollStatus(jobId: string) {
        const pollInterval = setInterval(async () => {
            if (!loading && statusMessage === 'Cancelled.') {
                clearInterval(pollInterval);
                return;
            }
            try {
                const response = await fetch(`http://localhost:8000/api/status/${jobId}`);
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
            const response = await fetch(`http://localhost:8000/api/download/${jobId}`);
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
    <div class="app-content {hasGenerated ? 'split-active' : ''}">
        <main class="left-panel {visible ? 'fade-in' : ''}">
            <div class="panel-spacer {!(loading || hasGenerated) ? 'active' : ''}"></div>
            <header class="page-header">
                <div class="header-main">
                    <h1>> Dudley</h1>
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
                        <div class="field tutor-field">
                            <label for="tutor-name">Tutor</label>
                            <input id="tutor-name" type="text" bind:value={tutorName} placeholder="Tutor Name" />
                        </div>
                        <div class="divider"></div>
                        <div class="field">
                            <label for="difficulty">Level</label>
                            <select id="difficulty" bind:value={difficulty}>
                                <option value="Easy">Easy</option>
                                <option value="Medium">Medium</option>
                                <option value="Hard">Hard</option>
                                <option value="Trial Level">Trial</option>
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
                    <label for="topic">Topic & Instructions</label>
                    <textarea id="topic" bind:value={topic} placeholder="Describe the focus of your worksheet..." rows="5" onkeydown={handleKeydown}></textarea>
                </div>
                <button class="send-btn" onclick={handleGenerate} disabled={loading || !topic}>
                    {#if loading}
                        <div class="spinner"></div>
                    {:else}
                        <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5"><line x1="22" y1="2" x2="11" y2="13"></line><polygon points="22 2 15 22 11 13 2 9 22 2"></polygon></svg>
                    {/if}
                </button>
            </div>

            {#if loading}
                <div class="status-bubble bubble">
                    <div class="progress-bar-container">
                        <div class="progress-bar" style="width: {progress * 100}%"></div>
                    </div>
                    <div class="status-content">
                        <p>{statusMessage} ({Math.round(progress * 100)}%)</p>
                        <button class="cancel-btn-small" onclick={handleCancel}>Cancel</button>
                    </div>
                </div>
            {/if}

            {#if pdfUrl && !loading}
                <div class="result-bubble bubble" transition:slide>
                    <div class="result-header">
                        <h2>Worksheet Ready</h2>
                        <div class="result-actions">
                            <a href={pdfUrl} download="Worksheet.pdf" class="download-link">Download</a>
                            <button class="action-btn" onclick={() => hasGenerated = !hasGenerated}>
                                {hasGenerated ? 'Close Preview' : 'Open Preview'}
                            </button>
                        </div>
                    </div>
                </div>
            {/if}

            {#if errorMessage}
                <div class="error-bubble bubble">
                    <h3>Errors</h3>
                    <p>{errorMessage}</p>
                </div>
            {/if}
            <div class="panel-spacer active"></div>
        </main>

        <aside class="right-panel {hasGenerated ? 'show' : ''}">
            <button class="close-panel-btn" onclick={closePreview} aria-label="Close preview">
                <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><line x1="18" y1="6" x2="6" y2="18"></line><line x1="6" y1="6" x2="18" y2="18"></line></svg>
            </button>
            
            {#if pdfUrl}
                <iframe src={pdfUrl} title="Document Preview" class="pdf-frame"></iframe>
            {:else if loading}
                 <div class="preview-placeholder">
                    <div class="pulse-loader"></div>
                    <p>Generation in progress...</p>
                </div>
            {:else}
                <div class="preview-placeholder">
                    <div class="placeholder-icon">
                        <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1"><path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z"></path><polyline points="14 2 14 8 20 8"></polyline><line x1="16" y1="13" x2="8" y2="13"></line><line x1="16" y1="17" x2="8" y2="17"></line><polyline points="10 9 9 9 8 9"></polyline></svg>
                    </div>
                    <p>Document preview will appear here</p>
                </div>
            {/if}
        </aside>
    </div>
</div>

<style>
    .app-wrapper { display: flex; align-items: center; justify-content: center; width: 100vw; height: 100vh; }
    .app-content { display: flex; width: 100%; max-width: 750px; height: 90vh; transition: all 0.7s cubic-bezier(0.16, 1, 0.3, 1); gap: 0; }
    .app-content.split-active { max-width: 1350px; gap: 2.5rem; }

    .left-panel { 
        flex: 1.2; 
        opacity: 0; 
        transform: translateY(10px); 
        transition: opacity 0.6s, transform 0.6s; 
        display: flex; 
        flex-direction: column; 
        overflow-y: auto; 
        padding: 4px 8px;
        min-width: 650px;
    }
    
    .panel-spacer {
        flex: 0;
        transition: flex 0.7s cubic-bezier(0.16, 1, 0.3, 1);
    }
    .panel-spacer.active {
        flex: 1;
    }
    .fade-in { opacity: 1; transform: translateY(0); }

    .right-panel { 
        flex: 1; 
        background: var(--bg-primary); 
        border-radius: var(--radius-lg); 
        border: 1px solid var(--border-tertiary); 
        opacity: 0; 
        position: relative; 
        transition: all 0.7s cubic-bezier(0.16, 1, 0.3, 1); 
        display: flex; 
        flex-direction: column;
        overflow: hidden;
        width: 0;
    }

    .right-panel.show { width: auto; opacity: 1; }

    .close-panel-btn { 
        position: absolute; 
        bottom: 2rem; 
        left: 50%; 
        transform: translateX(-50%); 
        background: var(--bg-secondary); 
        border: none; 
        color: var(--text-secondary); 
        width: 48px; 
        height: 48px; 
        border-radius: 50%; 
        cursor: pointer; 
        display: flex; 
        align-items: center; 
        justify-content: center; 
        z-index: 20; 
        transition: all 0.2s; 
        box-shadow: 0 4px 12px rgba(0,0,0,0.3); 
    }
    .close-panel-btn:hover { background: var(--border-secondary); color: var(--text-primary); transform: translateX(-50%) translateY(-2px); }
    .close-panel-btn svg { width: 24px; height: 24px; }

    .page-header { margin-bottom: 2rem; }
    .header-main { display: flex; align-items: baseline; gap: 1.5rem; }
    h1 { font-size: 48px; font-weight: 500; margin: 0; }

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

    .options-dropdown { margin-bottom: 1.5rem; overflow: hidden; }

    .bubble { background: var(--bg-primary); border: 1px solid var(--border-tertiary); margin-bottom: 1.5rem; border-radius: var(--radius-lg); box-shadow: 0 4px 20px rgba(0,0,0,0.2); box-sizing: border-box; }
    
    .options-bar { 
        display: flex; 
        align-items: center; 
        justify-content: space-between; 
        padding: 1.25rem 2rem; 
        border-radius: var(--radius-full); 
        margin-bottom: 0;
    }
    .divider { width: 1px; height: 32px; background: var(--border-tertiary); margin: 0 0.5rem; }
    
    .prompt-bubble { padding: 1.5rem 2rem; position: relative; }
    .error-bubble, .result-bubble, .status-bubble { padding: 1.5rem 2rem; }

    .field { display: flex; flex-direction: column; }
    .tutor-field { flex: 1; }
    .marks-field { width: 90px; }
    
    label { font-size: 13px; font-weight: 600; color: var(--text-tertiary); text-transform: uppercase; letter-spacing: 0.1em; margin-bottom: 4px; }
    input, select, textarea { width: 100%; padding: 4px 0; font-size: 18px; background: transparent; border: none; color: var(--text-primary); font-family: inherit; }
    input:focus, select:focus, textarea:focus { outline: none; }
    textarea { resize: none; font-size: 22px; padding-top: 12px; }

    .send-btn { position: absolute; bottom: 1.5rem; right: 1.5rem; width: 56px; height: 56px; border-radius: 50%; background: var(--accent-info); border: none; color: #1a1a18; cursor: pointer; transition: all 0.2s; display: flex; align-items: center; justify-content: center; }
    .send-btn:hover:not(:disabled) { transform: translateY(-2px); background: #e1f0c0; }
    .send-btn:disabled { background: var(--bg-secondary); color: var(--text-tertiary); }
    .send-btn svg { width: 22px; height: 22px; }

    .pdf-frame { flex: 1; border: none; background: white; width: 100%; height: 100%; }
    
    .status-bubble { display: flex; flex-direction: column; gap: 1rem; }
    .status-content { display: flex; align-items: center; justify-content: space-between; }
    .status-content p { margin: 0; font-size: 18px; color: var(--text-secondary); }

    .progress-bar-container { width: 100%; height: 6px; background: var(--bg-secondary); border-radius: var(--radius-full); overflow: hidden; }
    .progress-bar { height: 100%; background: var(--accent-info); transition: width 0.4s; }
    
    .cancel-btn-small { background: transparent; border: 1px solid var(--border-secondary); color: var(--text-tertiary); padding: 6px 14px; border-radius: var(--radius-full); cursor: pointer; font-size: 14px; transition: all 0.2s; }
    .cancel-btn-small:hover { border-color: var(--accent-danger); color: var(--accent-danger); }

    .result-header { display: flex; align-items: center; justify-content: space-between; width: 100%; }
    .result-actions { display: flex; align-items: center; gap: 1.5rem; }
    .result-bubble h2 { margin: 0; font-size: 24px; font-weight: 500; }
    .download-link { color: var(--accent-info); text-decoration: none; font-weight: 500; font-size: 18px; border-bottom: 1px solid transparent; transition: border 0.2s; }
    .download-link:hover { border-color: var(--accent-info); }
    .action-btn { background: transparent; border: 1px solid var(--border-secondary); color: var(--text-primary); padding: 8px 16px; border-radius: var(--radius-full); cursor: pointer; font-size: 15px; transition: all 0.2s; font-family: inherit; }
    .action-btn:hover { border-color: var(--accent-info); background: rgba(241, 255, 217, 0.05); }

    .error-bubble h3 { margin: 0 0 0.5rem 0; font-size: 18px; font-weight: 600; color: var(--text-primary); }
    .error-bubble p { margin: 0; font-size: 18px; color: var(--text-secondary); }

    .preview-placeholder { flex: 1; display: flex; flex-direction: column; align-items: center; justify-content: center; text-align: center; color: var(--text-tertiary); padding: 1.5rem 2rem; }
    .placeholder-icon { margin-bottom: 1.5rem; opacity: 0.15; }
    .placeholder-icon svg { width: 80px; height: 80px; }

    .pulse-loader { width: 56px; height: 56px; border-radius: 50%; background: var(--accent-info); margin-bottom: 2rem; animation: pulse 1.5s ease-in-out infinite; opacity: 0.4; }
    @keyframes pulse { 0% { transform: scale(0.8); opacity: 0.3; } 50% { transform: scale(1.1); opacity: 0.6; } 100% { transform: scale(0.8); opacity: 0.3; } }

    .spinner { width: 24px; height: 24px; border: 2px solid rgba(255,255,255,0.1); border-radius: 50%; border-top-color: var(--accent-info); animation: spin 0.8s linear infinite; }
    @keyframes spin { to { transform: rotate(360deg); } }
</style>
