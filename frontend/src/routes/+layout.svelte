<script lang="ts">
	import favicon from '$lib/assets/favicon.svg';

	let { children } = $props();
</script>

<svelte:head>
	<link rel="icon" href={favicon} />
</svelte:head>

{@render children()}

<footer class="footnote">
	<p>© 2026 <a href="https://sydneyscholarstutoring.com" target="_blank" rel="noopener noreferrer">Sydney Scholars</a></p>
</footer>

<style>
	:global(:root) {
		--bg-primary: #1a1a18;
		--bg-secondary: #242421;
		--bg-tertiary: #111110;
		--text-primary: #ececec;
		--text-secondary: #a1a19a;
		--text-tertiary: #6b6b64;
		--border-tertiary: rgba(255, 255, 255, 0.08);
		--border-secondary: rgba(255, 255, 255, 0.15);
		--accent-info: #f1ffd9;
		--accent-danger: #ef4444;
		--radius-lg: 28px;
		--radius-full: 9999px;
	}

	:global(body) {
		font-family: 'Ibarra Real Nova', serif;
		background-color: var(--bg-tertiary);
		color: var(--text-primary);
		margin: 0;
		padding: 0;
		overflow: hidden;
	}

	.footnote {
		position: fixed;
		bottom: 1.5rem;
		left: 2rem;
		font-family: inherit;
		font-size: 0.75rem;
		color: var(--text-tertiary);
		opacity: 0.6;
		z-index: 1000;
	}

	.footnote a {
		color: inherit;
		text-decoration: none;
		transition: color 0.2s ease;
	}

	.footnote a:hover {
		color: var(--text-secondary);
		text-decoration: underline;
	}
</style>
