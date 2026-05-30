import React, { useState } from 'react';
import axios from 'axios';
import './App.css';

function App() {
  const [query, setQuery] = useState('');
  const [jobId, setJobId] = useState('');
  const [status, setStatus] = useState('');
  const [result, setResult] = useState('');

  const handleScrape = async () => {
    if (!query.trim()) {
      setStatus('Please enter a valid natural language query.');
      return;
    }
    try {
      setStatus('Initializing Agentic Crew...');
      const response = await axios.post('http://localhost:8000/v1/scrape', { query });
      setJobId(response.data.job_id);
      pollResults(response.data.job_id);
    } catch (error) {
      setStatus('Self-Healing Triggered: Backend connection failed. Ensure FastAPI is running.');
    }
  };

  const pollResults = (id) => {
    const interval = setInterval(async () => {
      try {
        const response = await axios.get(`http://localhost:8000/v1/requests/${id}`);
        if (response.data.status === 'COMPLETED') {
          setStatus('COMPLETED');
          setResult(typeof response.data.data === 'object' ? JSON.stringify(response.data.data, null, 2) : response.data.data);
          clearInterval(interval);
        } else if (response.data.status === 'FAILED') {
          setStatus(`FAILED: ${response.data.error}`);
          clearInterval(interval);
        } else {
          setStatus(`Agents Running: ${response.data.status}`);
        }
      } catch (err) {
        setStatus('Polling error. Retrying connection...');
      }
    }, 4000);
  };

  return (
    <div className="App">
      <header className="App-header">
        <div className="title-container">
          <h1 className="main-title">UMSA</h1>
          <p className="subtitle">Universal Multi-Site Agent — Zee Cine Awards Extraction Dashboard</p>
        </div>
        
        <div className="search-box-container">
          <input 
            type="text" 
            value={query} 
            onChange={(e) => setQuery(e.target.value)} 
            placeholder="e.g., Collect actors, songs, and live YouTube metrics for 2025 Zee Cine Awards nominations"
            className="modern-input"
          />
          <button onClick={handleScrape} className="execute-btn">
            Execute AI Agents
          </button>
        </div>

        <div className="status-monitor">
          <h3>System Status: <span className={`status-text ${status.toLowerCase().replace(/[^a-z]/g, '')}`}>{status || 'IDLE'}</span></h3>
          {jobId && <p className="job-id-display">Job Trace Identifier: <code>{jobId}</code></p>}
          
          {result && (
            <div className="result-card animate-fade-in">
              <h4>Unified Tabular JSON Object (Persisted to PostgreSQL)</h4>
              <pre className="json-render">{result}</pre>
            </div>
          )}
        </div>
      </header>
    </div>
  );
}

export default App;