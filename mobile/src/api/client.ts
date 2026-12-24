import { API_BASE_URL } from '../config/api';
import { getToken } from './token';
export class ApiError extends Error { constructor(public status:number,msg:string){super(msg);} }
export async function apiFetch<T>(path:string,init:RequestInit={}):Promise<T>{
  if(!path.startsWith('/')) throw new Error('Chemin API invalide');
  const token=await getToken();
  const res=await fetch(`${API_BASE_URL}${path}`,{...init,headers:{'Content-Type':'application/json',...(token?{Authorization:`Bearer ${token}`}:{}),...(init.headers??{})}});
  if(res.status===401) throw new ApiError(401,'Session expirée, reconnectez-vous');
  if(res.status===429) throw new ApiError(429,'Trop de requêtes, réessayez plus tard');
  if(!res.ok) throw new ApiError(res.status,`Erreur API ${res.status}`);
  return res.json() as Promise<T>;
}
