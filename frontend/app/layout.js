import "./globals.css";

export const metadata = {
  title: "Voice Assistant Console",
  description: "Frontend utama untuk pipeline speech-to-speech code-switching ID-EN-AR.",
};

export default function RootLayout({ children }) {
  return (
    <html lang="id">
      <body>{children}</body>
    </html>
  );
}
