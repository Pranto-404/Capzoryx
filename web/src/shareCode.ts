/** The code in an organisation's request link. Same letters as CODE_LETTERS in api/app/organisations.py. */
export const SHARE_CODE=/^[A-HJKMNP-Z2-9]{12}$/;
export const SHARE_KEY='capzoryx-share-code';
export const storedShareCode=()=>{try{return sessionStorage.getItem(SHARE_KEY)||'';}catch{return '';}};
export const forgetShareCode=()=>{try{sessionStorage.removeItem(SHARE_KEY);}catch{/* optional */}};
