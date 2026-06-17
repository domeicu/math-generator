<script lang="ts">
	import favicon from '$lib/assets/favicon.svg';
	import '../styles.css';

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
		--bg-primary: #12101c;
		--bg-secondary: var(--color-accent3);
		--bg-tertiary: var(--color-bg-dark);
		--text-primary: var(--color-accent);
		--text-secondary: var(--color-accent2);
		--text-tertiary: var(--color-accent3);
		--border-tertiary: rgba(223, 255, 144, 0.08);
		--border-secondary: rgba(223, 255, 144, 0.15);
		--accent-info: var(--color-accent);
		--accent-danger: #ef4444;
		--radius-lg: 28px;
		--radius-full: 9999px;
	}

	.footnote {
		position: fixed;
		bottom: 1.5rem;
		width: 100%;
		text-align: center;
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
