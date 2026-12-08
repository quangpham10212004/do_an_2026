export default function BrandMark({ width = 38, height = 32 }: { width?: number; height?: number }) {
  return (
    <svg width={width} height={height} viewBox="0 0 38 32" fill="none" aria-hidden="true">
      <path
        d="M5 27V7.5C5 5.8 7.1 5 8.2 6.2L19 18L29.8 6.2C30.9 5 33 5.8 33 7.5V27"
        stroke="currentColor"
        strokeWidth="5"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
    </svg>
  );
}
