import { usePolling } from './usePolling'
import Header from './components/Header'
import KpiCards from './components/KpiCards'
import CostChart from './components/CostChart'
import EventFeed from './components/EventFeed'
import ItemsTable from './components/ItemsTable'
import HistoryTable from './components/HistoryTable'

export default function App() {
  usePolling(1000)
  return (
    <div className="app">
      <Header />
      <main>
        <KpiCards />
        <div className="row">
          <CostChart />
          <EventFeed />
        </div>
        <ItemsTable />
        <HistoryTable />
      </main>
    </div>
  )
}
