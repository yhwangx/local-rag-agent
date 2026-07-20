import { AppProvider } from './contexts/AppContext';
import { Layout } from './components/Layout';

export default function App() {
  return (
    <AppProvider>
      <Layout />
    </AppProvider>
  );
}
